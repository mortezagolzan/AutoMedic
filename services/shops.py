"""The Shops agent and its private map listings.

The shops are real and come from OpenStreetMap. We do not rate them, and a listing never
means that a shop is open or has a free appointment.
"""

import json
import math
import os
import time
from urllib.parse import quote_plus

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from services.a2a import SHOPS_CARD, FindShops
from services.common import (
    MAP_SEARCH,
    MOST_SHOPS,
    ROOT,
    SHOP_TOOL,
    Place,
    Shop,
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


FILE = json.loads((ROOT / "data/shops.json").read_text())
# How far a shop may be from the city centre or from the driver, in kilometres.
REACH = 12
# Sharing a location helps only in the city the driver asks about.
SAME_CITY = 40


def distance(a, b):
    """Straight line, in kilometres."""
    (lat, lon), (there, here) = a, b
    x = math.radians(here - lon) * math.cos(math.radians((lat + there) / 2))
    return 6371 * math.hypot(math.radians(there - lat), x)


def closest(point, reach=REACH):
    """The closest shops, each name once."""
    found = {}
    for listing in FILE["shops"]:
        km = round(distance(point, (listing["lat"], listing["lon"])), 1)
        if km <= reach:
            rest = {k: v for k, v in listing.items() if k not in ("lat", "lon")}
            shop = Shop(**rest, km=km)
            same = found.setdefault(shop.name.lower(), shop)
            if km < same.km:
                found[shop.name.lower()] = shop
    return sorted(found.values(), key=lambda s: (s.km, s.id))[:MOST_SHOPS]


@server.tool(name=SHOP_TOOL)
async def find_nearby_mechanics(place: Place) -> Shops:
    """Return the repair shops closest to the driver, or else to the city centre."""
    listed = town(place.city)
    trace("tools/call", "candidate", tool=SHOP_TOOL, evidence=str(bool(listed)))
    name = f"{listed['name']}, {listed['province']}" if listed else place.city
    shops, start = [], "centre"
    if listed:
        centre = (listed["lat"], listed["lon"])
        driver = place.near and (place.near.lat, place.near.lon)
        if driver and distance(driver, centre) <= SAME_CITY:
            shops = closest(driver)
        # Nothing close by, or no location: the city centre is the better start.
        start = "driver" if shops else "centre"
        shops = shops or closest(centre)
    return Shops(
        city=name,
        measuredFrom=start,
        shops=shops,
        dataDate=FILE["dataDate"],
        search=MAP_SEARCH + quote_plus(f"car repair {name}"),
    )


async def find(wanted):
    started = time.monotonic()
    async with tools(
        os.environ["SHOPS_URL"] + "/mcp", os.environ["MAP_KEY"], {SHOP_TOOL}, 4
    ) as call:
        found = Shops.model_validate(
            await call(SHOP_TOOL, {"place": wanted.place.model_dump(exclude_none=True)})
        )
    return ShopsResult(
        found=found,
        steps=[step("Map listings (MCP)", started, f"{len(found.shops)} shops")],
    )


app = helper(
    "SHOPS_KEY", SHOPS_CARD, FindShops, find, guarded(server, "MAP_KEY", "place")
)
