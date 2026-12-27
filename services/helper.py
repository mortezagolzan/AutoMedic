"""An agent that ends every task at once and keeps nothing.

It shares one process with its private MCP server to save memory on the free server, but
still reaches that server over MCP with a separate key.
"""

import re
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import FastAPI, HTTPException, Request
from mcp import McpError
from pydantic import TypeAdapter, ValidationError

from services.a2a import DISCOVERY, Control, Task
from services.common import authorized, trace


def helper(key, card, request_type, work, registry):
    """The ASGI app. `work` turns the request's data and its owner into the result."""
    agent = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    calls = TypeAdapter(request_type | Control)

    def authenticate(request):
        if not authorized(request.headers, key):
            raise HTTPException(403)

    @agent.get(DISCOVERY)
    async def discover(request: Request):
        authenticate(request)
        trace("agent-card", "discovered")
        return card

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
        wanted = message.parts[0].data
        try:
            found = await work(wanted, owner)
        except (httpx.HTTPError, ValueError, TimeoutError, ExceptionGroup, McpError):
            return error(-32603, "Registry unavailable")
        # The same message always gets the same task.
        ref = uuid5(NAMESPACE_URL, f"{owner}/{message.messageId}")
        task = Task.validate_python(
            {
                "id": ref,
                "contextId": message.contextId,
                "status": {"state": "TASK_STATE_COMPLETED"},
                "artifacts": [
                    {"artifactId": uuid5(ref, "result"), "parts": [{"data": found}]}
                ],
            }
        )
        trace("SendMessage", "TASK_STATE_COMPLETED", tool=wanted.skill)
        return {
            **rpc,
            "result": {"task": task.model_dump(mode="json", exclude_none=True)},
        }

    async def app(scope, receive, send):
        if scope["type"] == "lifespan" or scope.get("path") == "/mcp":
            return await registry(scope, receive, send)
        return await agent(scope, receive, send)

    return app
