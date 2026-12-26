"""The Visualization agent and its private scene registry.

They share one process to save memory on the free server, but the agent still reaches the
registry over MCP with its own key. The agent keeps no state: every request ends at once.
"""

import os
import re
import time
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import FastAPI, HTTPException, Request
from mcp import McpError
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import TypeAdapter, ValidationError

from services.a2a import DISCOVERY, SHOW_CARD, Control, Show, Task
from services.common import (
    SCENE_TOOL,
    SCENES,
    Component,
    Scene,
    SceneResult,
    authorized,
    step,
    trace,
)
from services.mcp import guarded, tools

server = FastMCP(
    "Scenes",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(allowed_hosts=["127.0.0.1:*"]),
)


@server.tool(name=SCENE_TOOL)
async def get_component_location(component: Component) -> Scene:
    """Return the reviewed view that shows this part."""
    trace("tools/call", "candidate", tool=SCENE_TOOL, evidence=component)
    return Scene(**SCENES[component])


registry = guarded(server, "SCENE_KEY", "component")
agent = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
calls = TypeAdapter(Show | Control)


async def app(scope, receive, send):
    if scope["type"] == "lifespan" or scope.get("path") == "/mcp":
        return await registry(scope, receive, send)
    return await agent(scope, receive, send)


def authenticate(request):
    if not authorized(request.headers, "VISUALIZATION_KEY"):
        raise HTTPException(403)


@agent.get(DISCOVERY)
async def card(request: Request):
    authenticate(request)
    trace("agent-card", "discovered")
    return SHOW_CARD


async def find(component):
    async with tools(
        os.environ["VISUALIZATION_URL"] + "/mcp",
        os.environ["SCENE_KEY"],
        {SCENE_TOOL},
        4,
    ) as call:
        scene = Scene.model_validate(await call(SCENE_TOOL, {"component": component}))
    if scene.focus != component:
        raise ValueError("Wrong part")
    return scene


@agent.post("/a2a")
async def handle(request: Request):
    authenticate(request)
    owner = request.headers.get("x-owner", "")
    if not re.fullmatch("[a-f0-9]{64}", owner):
        raise HTTPException(403)
    try:
        raw = await request.json()
    except ValueError:
        raw = None
    rpc = {"jsonrpc": "2.0", "id": raw.get("id") if isinstance(raw, dict) else None}

    def error(code, message):
        return {**rpc, "error": {"code": code, "message": message}}

    if request.headers.get("a2a-version") != "1.0":
        return error(-32009, "Unsupported version")
    try:
        call = calls.validate_python(raw)
    except ValidationError:
        return error(-32602, "Invalid parameters")
    if isinstance(call, Control) or call.params.message.taskId:
        # Finished tasks are not kept, and none are ever left waiting.
        return error(-32001, "Task not found")
    message = call.params.message
    started = time.monotonic()
    wanted = message.parts[0].data
    try:
        scene = await find(wanted.component)
    except (httpx.HTTPError, ValueError, TimeoutError, ExceptionGroup, McpError):
        return error(-32603, "Scene registry unavailable")
    # Only parts of the same assembly can be highlighted together.
    scene.highlight = [
        part
        for part in dict.fromkeys(wanted.highlight)
        if part != scene.focus and SCENES[part]["assembly"] == scene.assembly
    ]
    found = SceneResult(
        scene=scene, steps=[step("Scene registry (MCP)", started, scene.name)]
    )
    # The same message always gets the same task.
    ref = uuid5(NAMESPACE_URL, f"{owner}/{message.messageId}")
    task = Task.validate_python(
        {
            "id": ref,
            "contextId": message.contextId,
            "status": {"state": "TASK_STATE_COMPLETED"},
            "artifacts": [
                {"artifactId": uuid5(ref, "scene"), "parts": [{"data": found}]}
            ],
        }
    )
    trace("SendMessage", "TASK_STATE_COMPLETED", tool="show-component")
    return {**rpc, "result": {"task": task.model_dump(mode="json", exclude_none=True)}}
