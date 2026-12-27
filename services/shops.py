"""The Shops agent and its private map listings.

The shops are real and come from OpenStreetMap. We do not rate them, and a listing never
means that a shop is open or has a free appointment.
"""

import os
import time
from urllib.parse import quote_plus

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from services.a2a import SHOPS_CARD, AskShops
from services.bookings import ACTIONS, TOOLS, register
from services.common import (
    BOOK_SKILL,
    MAP_SEARCH,
    SHOP_TOOL,
    BookingResult,
    Outcome,
    Place,
    Shops,
    ShopsResult,
    step,
    trace,
)
from services.helper import helper
from services.listings import FILE, around
from services.mcp import guarded, tools

server = FastMCP(
    "Repair shops",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(allowed_hosts=["127.0.0.1:*"]),
)

register(server)


@server.tool(name=SHOP_TOOL)
async def find_nearby_mechanics(place: Place) -> Shops:
    """Return the repair shops closest to the driver, or else to the city centre."""
    name, start, point, shops = around(place)
    trace("tools/call", "candidate", tool=SHOP_TOOL, evidence=str(bool(point)))
    return Shops(
        city=name,
        measuredFrom=start,
        shops=shops,
        dataDate=FILE["dataDate"],
        search=MAP_SEARCH + quote_plus(f"car repair {name}"),
    )


async def work(wanted, owner):
    started = time.monotonic()
    book = wanted.skill == BOOK_SKILL
    # Saving a booking takes several trips to the database.
    seconds = 12 if book else 4
    async with tools(
        os.environ["SHOPS_URL"] + "/mcp",
        os.environ["MAP_KEY"],
        {SHOP_TOOL, *TOOLS},
        seconds,
    ) as call:
        if book:
            asked = wanted.appointment
            data = asked.model_dump(mode="json", exclude_none=True) | {"owner": owner}
            outcome = Outcome.model_validate(
                await call(ACTIONS[asked.action], {"appointment": data})
            )
            return BookingResult(
                outcome=outcome,
                steps=[step("Demo calendar (MCP)", started, "Practice bookings only")],
            )
        found = Shops.model_validate(
            await call(SHOP_TOOL, {"place": wanted.place.model_dump(exclude_none=True)})
        )
    return ShopsResult(
        found=found,
        steps=[step("Map listings (MCP)", started, f"{len(found.shops)} shops")],
    )


app = helper(
    "SHOPS_KEY",
    SHOPS_CARD,
    AskShops,
    work,
    guarded(server, "MAP_KEY", "place", "appointment"),
)
