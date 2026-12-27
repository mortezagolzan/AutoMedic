"""Practice appointments. The shops are real, but the times are invented and no shop is
ever contacted.

Nothing is written from a chat message. The page first asks for a review of one action, and
only the driver's own click sends that review back. A review is signed, belongs to one chat
and one action, and carries the ID the booking will have, so it can only be used once.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta
from uuid import uuid4

from services.common import (
    BOOK_TOOL,
    CALENDAR,
    CANCEL_TOOL,
    MOST_SHOPS,
    REVIEW_TOOL,
    TIMES_TOOL,
    Booking,
    Fresh,
    Garage,
    Outcome,
    Owned,
    Receipt,
    Review,
    Times,
    database,
    trace,
)
from services.listings import LISTED, around, called, home, zone
from services.store import Store

store = Store("shops", database("bookings"))
SECRET = secrets.token_bytes(32)
DAYS_AHEAD = 14
NOTICE = 3600
REVIEW_SECONDS = 600
# Limits for one chat and for everyone in a day, so nobody can fill the calendar.
MOST_EACH = 2
MOST_A_DAY = 60


def openings(shop, now):
    """The invented start times of one shop, as UTC seconds. Hours are local time."""
    local = zone(home(shop))
    # The same shop always keeps the same hours.
    pick = int(hashlib.sha256(shop.encode()).hexdigest(), 16) % len(CALENDAR["hours"])
    hours = CALENDAR["hours"][pick]
    today = datetime.fromtimestamp(now, local).date()
    hour, minute = map(int, hours["first"].split(":"))
    end_hour, end_minute = map(int, hours["last"].split(":"))
    first, last = hour * 60 + minute, end_hour * 60 + end_minute
    times = []
    for n in range(DAYS_AHEAD):
        day = today + timedelta(days=n)
        if day.weekday() not in hours["days"]:
            continue
        for m in range(first, last + 1, hours["every"]):
            at = datetime(day.year, day.month, day.day, m // 60, m % 60, tzinfo=local)
            if at.timestamp() >= now + NOTICE:
                times.append(int(at.timestamp()))
    return times


def booked(id, shop, service, starts):
    """A booking with the shop's details, which come only from our own list."""
    city = home(shop)
    return Booking(
        id=id,
        shop=shop,
        name=LISTED[shop]["name"],
        city=city["name"],
        zone=zone(city).key,
        service=service,
        starts=starts,
    )


async def diary(owner, shops):
    """The free times of these shops, and this chat's own bookings."""
    now = time.time()
    row = await store.run("diary", owner)
    taken = {(shop, starts) for shop, starts in json.loads(row["taken"])}
    return Fresh(
        times={
            shop: [t for t in openings(shop, now) if (shop, t) not in taken]
            for shop in shops
            if shop in LISTED
        },
        yours=[booked(**b) for b in json.loads(row["yours"]) if b["shop"] in LISTED],
    )


def seal(action, owner, booking, expires):
    data = {
        "action": action,
        "owner": owner,
        "booking": booking.model_dump(mode="json"),
        "expires": expires,
    }
    body = base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
    return f"{body}.{hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()}"


def unseal(token, action, owner):
    """What was reviewed and until when, or None if it is not this chat's review."""
    body, _, signature = token.partition(".")
    expected = hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    if (data["action"], data["owner"]) != (action, owner):
        return None
    return Booking.model_validate(data["booking"]), data["expires"]


def reviewed(action, owner, booking):
    expires = int(time.time()) + REVIEW_SECONDS
    token = seal(action, owner, booking, expires)
    return Outcome(
        review=Review(token=token, action=action, booking=booking, expires=expires)
    )


def refused(problem):
    trace("booking", "refused", evidence=problem)
    return Outcome(problem=problem)


async def times(asked: Owned):
    """Open the calendar: the shop the driver named, then the closest ones."""
    if asked.action == "refresh":
        return Outcome(fresh=await diary(asked.owner, asked.shops))
    city, start, point, shops = around(asked.place)
    if not shops:
        return refused("nowhere")
    picked = asked.named and called(asked.named, point)
    if picked:
        shops = [picked, *(s for s in shops if s.id != picked.id)][: MOST_SHOPS + 1]
    current = await diary(asked.owner, [s.id for s in shops])
    return Outcome(
        times=Times(
            city=city,
            zone=zone(home(shops[0].id)).key,
            measuredFrom=start,
            garages=[
                Garage(id=s.id, name=s.name, km=s.km, times=current.times[s.id])
                for s in shops
            ],
            picked=picked.id if picked else None,
            unlisted=None if picked else asked.named,
            yours=current.yours,
        )
    )


async def review(asked: Owned):
    """Check one action and hand back what the driver would agree to. Writes nothing."""
    current = await diary(asked.owner, [asked.shop] if asked.shop else [])
    if asked.action == "review-cancel":
        mine = next((b for b in current.yours if b.id == asked.booking), None)
        return reviewed("cancel", asked.owner, mine) if mine else refused("unknown")
    if asked.shop not in LISTED:
        return refused("unknown")
    if asked.starts not in current.times[asked.shop]:
        return refused("taken")
    if len(current.yours) >= MOST_EACH:
        return refused("limit")
    booking = booked(uuid4(), asked.shop, asked.service, asked.starts)
    return reviewed("confirm", asked.owner, booking)


async def confirm(asked: Owned):
    found = unseal(asked.review, "confirm", asked.owner)
    if not found:
        return refused("expired")
    booking, expires = found

    async def earlier():
        """The same click sent twice gets the same receipt."""
        row = await store.run("booking", str(booking.id), asked.owner)
        if not row:
            return None
        if row["cancelled"]:
            return refused("expired")
        return Outcome(receipt=Receipt(action="confirm", booking=booking))

    if before := await earlier():
        return before
    if expires < time.time():
        return refused("expired")
    written = await store.run(
        "book",
        str(booking.id),
        asked.owner,
        booking.shop,
        booking.service,
        booking.starts,
        MOST_A_DAY,
        asked.owner,
        MOST_EACH,
    )
    if not written:
        if before := await earlier():
            return before
        current = await diary(asked.owner, [booking.shop])
        free = booking.starts in current.times[booking.shop]
        return refused("limit" if free else "taken")
    trace("booking", "confirmed")
    return Outcome(receipt=Receipt(action="confirm", booking=booking))


async def cancel(asked: Owned):
    found = unseal(asked.review, "cancel", asked.owner)
    if not found:
        return refused("expired")
    booking, expires = found
    row = await store.run("booking", str(booking.id), asked.owner)
    if not row:
        return refused("unknown")
    if not row["cancelled"]:
        if expires < time.time():
            return refused("expired")
        await store.run("cancel", str(booking.id), asked.owner)
        trace("booking", "cancelled")
    return Outcome(receipt=Receipt(action="cancel", booking=booking))


TOOLS = {
    TIMES_TOOL: times,
    REVIEW_TOOL: review,
    BOOK_TOOL: confirm,
    CANCEL_TOOL: cancel,
}
# Which tool serves each action that the page or the chat can ask for.
ACTIONS = {
    "times": TIMES_TOOL,
    "refresh": TIMES_TOOL,
    "review": REVIEW_TOOL,
    "review-cancel": REVIEW_TOOL,
    "confirm": BOOK_TOOL,
    "cancel": CANCEL_TOOL,
}
ABOUT = {
    TIMES_TOOL: "List invented free times at the shops near a driver, for practice only.",
    REVIEW_TOOL: "Prepare one booking or cancellation for the driver to confirm.",
    BOOK_TOOL: "Save a practice booking that the driver has reviewed and confirmed.",
    CANCEL_TOOL: "Cancel a practice booking after its own review.",
}


def register(server):
    for name, work in TOOLS.items():

        def tool(work):
            async def run(appointment: Owned) -> Outcome:
                return await work(appointment)

            return run

        server.tool(name=name, description=ABOUT[name])(tool(work))
