"""The Visualization agent and its private scene registry."""

import os
import time

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from services.a2a import SHOW_CARD, Show
from services.common import (
    SCENE_TOOL,
    SCENES,
    Component,
    Scene,
    SceneResult,
    step,
    trace,
)
from services.helper import helper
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


async def view(wanted, owner):
    started = time.monotonic()
    scene = await find(wanted.component)
    # Only parts of the same assembly can be highlighted together.
    scene.highlight = [
        part
        for part in dict.fromkeys(wanted.highlight)
        if part != scene.focus and SCENES[part]["assembly"] == scene.assembly
    ]
    return SceneResult(
        scene=scene, steps=[step("Scene registry (MCP)", started, scene.name)]
    )


app = helper(
    "VISUALIZATION_KEY",
    SHOW_CARD,
    Show,
    view,
    guarded(server, "SCENE_KEY", "component"),
)
