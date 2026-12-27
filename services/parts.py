"""The Parts agent and its private catalogue.

Every shop, price and stock level in the catalogue is made up for the demo. The links are
real searches at Canadian stores, built here from fixed addresses and never by the model.
"""

import os
import time
from urllib.parse import quote_plus

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from services.a2a import PARTS_CARD, Compare
from services.common import (
    CATALOGUE,
    OFFER_TOOL,
    STORES,
    Listing,
    PartName,
    PartsResult,
    Quote,
    Quotes,
    StoreLink,
    step,
    trace,
    usable,
)
from services.helper import helper
from services.mcp import guarded, tools
from services.policy import sold

server = FastMCP(
    "Part offers",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(allowed_hosts=["127.0.0.1:*"]),
)


@server.tool(name=OFFER_TOOL)
async def find_part_offers(part: PartName) -> Listing:
    """Return every demo offer for this part, or none if it is not listed."""
    trace("tools/call", "candidate", tool=OFFER_TOOL, evidence=part)
    name = sold(part)
    if not name:
        return Listing(part=part)
    listed = CATALOGUE[name]
    return Listing(part=name, unit=listed["unit"], offers=listed["offers"])


def compare(offers, unit):
    """New, in stock, known to fit and sold in the same amount. Cheapest first.

    Shipping is not added, because it is often unknown.
    """
    good = [offer for offer in offers if usable(offer, unit)]
    return sorted(good, key=lambda offer: offer.priceCents)


def links(car, part):
    words = quote_plus(" ".join([*(str(x) for x in car if x), part]))
    year, make, model = car
    found = []
    if year and make and model:
        # RockAuto has no search by part, so this opens the car's own page.
        path = ",".join(quote_plus(str(x).lower()) for x in (make, year, model))
        found.append(StoreLink(store="RockAuto", url=STORES["RockAuto"] + path))
    return found + [
        StoreLink(store=store, url=STORES[store] + words)
        for store in ("PartSource", "Amazon.ca")
    ]


async def price(wanted, owner):
    started = time.monotonic()
    async with tools(
        os.environ["PARTS_URL"] + "/mcp", os.environ["OFFER_KEY"], {OFFER_TOOL}, 4
    ) as call:
        found = [
            Listing.model_validate(await call(OFFER_TOOL, {"part": part}))
            for part in wanted.parts
        ]
    # Two names can mean the same part.
    found = list({listing.part: listing for listing in found}.values())
    car = (wanted.year, wanted.make, wanted.model)
    quotes = [
        Quote(
            part=listing.part,
            unit=listing.unit,
            offers=compare(listing.offers, listing.unit),
            links=links(car, listing.part),
        )
        for listing in found
    ]
    kept = sum(len(q.offers) for q in quotes)
    total = sum(len(listing.offers) for listing in found)
    return PartsResult(
        offers=Quotes(car=" ".join(str(x) for x in car if x) or None, quotes=quotes),
        steps=[
            step("Demo catalogue (MCP)", started, f"{kept} of {total} offers kept"),
        ],
    )


app = helper(
    "PARTS_KEY", PARTS_CARD, Compare, price, guarded(server, "OFFER_KEY", "part")
)
