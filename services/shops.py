"""The Shops agent and its private map listings.

The shops are real and come from OpenStreetMap. We do not rate them, and a listing never
means that a shop is open or has a free appointment.
"""

import os
import time
from urllib.parse import quote_plus

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from services.a2a import SHOPS_CARD, FindShops
from services.common import (
    MAP,
    MAP_SEARCH,
    MOST_SHOPS,
    SHOP_TOOL,
    City,
    Shops,
    ShopsResult,
    step,
    trace,
)
from services.helper import helper
from services.mcp import guarded, tools
from services.policy import town

server = FastMCP(
    "Repair shops",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(allowed_hosts=["127.0.0.1:*"]),
)


@server.tool(name=SHOP_TOOL)
async def find_nearby_mechanics(city: City) -> Shops:
    """Return the repair shops closest to the centre of this city."""
    listed = town(city)
    trace("tools/call", "candidate", tool=SHOP_TOOL, evidence=str(bool(listed)))
    name = f"{listed['name']}, {listed['province']}" if listed else city
    return Shops(
        city=name,
        shops=listed["shops"][:MOST_SHOPS] if listed else [],
        dataDate=MAP["dataDate"],
        search=MAP_SEARCH + quote_plus(f"car repair {name}"),
    )


async def find(wanted):
    started = time.monotonic()
    async with tools(
        os.environ["SHOPS_URL"] + "/mcp", os.environ["MAP_KEY"], {SHOP_TOOL}, 4
    ) as call:
        found = Shops.model_validate(await call(SHOP_TOOL, {"city": wanted.city}))
    return ShopsResult(
        found=found,
        steps=[step("Map listings (MCP)", started, f"{len(found.shops)} shops")],
    )


app = helper(
    "SHOPS_KEY", SHOPS_CARD, FindShops, find, guarded(server, "MAP_KEY", "city")
)
