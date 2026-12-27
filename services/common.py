"""Shared boundary types and process-local SQLite utilities."""

import asyncio
import json
import logging
import os
import secrets
import sqlite3
import ssl
import time
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.vehicles import known, vin_check

ROOT = Path(__file__).resolve().parents[1]
TOOL = "search_technical_bulletins"
RECALL_TOOL = "check_vehicle_recalls"
RECALL_PAGE = "https://wwwapps.tc.gc.ca/Saf-Sec-Sur/7/VRDB-BDRV/search-recherche/detail.aspx?lang=eng&rn="
REVISION = "2025-11-25"
SKILL = "assess-bulletin"
SCENE_TOOL = "get_component_location"
SHOW_SKILL = "show-component"
OFFER_TOOL = "find_part_offers"
PARTS_SKILL = "compare-parts"
SCENES = {
    part: {"focus": part, **view}
    for part, view in json.loads(
        (ROOT / "visualization/component-registry.json").read_text()
    ).items()
}
# Made-up shops and prices, for the demo only.
CATALOGUE = {p["name"]: p for p in json.loads((ROOT / "data/parts.json").read_text())}
MOST_PARTS = 3
SHOP_TOOL = "find_nearby_mechanics"
SHOPS_SKILL = "find-shops"
# The cities we list repair shops for. The shops themselves are in data/shops.json.
CITIES = json.loads((ROOT / "data/cities.json").read_text())
MOST_SHOPS = 6
BOOK_SKILL = "practice-booking"
TIMES_TOOL = "check_appointment_availability"
REVIEW_TOOL = "review_appointment"
BOOK_TOOL = "book_appointment"
CANCEL_TOOL = "cancel_appointment"
# Invented opening hours for practice bookings, and the reasons for a visit.
CALENDAR = json.loads((ROOT / "data/calendar.json").read_text())
MAP_SEARCH = "https://www.google.com/maps/search/?api=1&query="
SEED = json.loads((ROOT / "data/bulletin.json").read_text())
NOTES = {n["id"]: n for n in json.loads((ROOT / "data/notes.json").read_text())}
MOST_RECALLS = 40
# These two can be set in .env. See .env.example.
HISTORY = min(20, max(2, int(os.getenv("CHAT_HISTORY") or 8)))
TTL = 60 * min(1440, max(1, int(os.getenv("SESSION_MINUTES") or 30)))
TLS = ssl.create_default_context()


def uid():
    return str(uuid4())


def database(name):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript((ROOT / "data" / f"{name}.sql").read_text())
    return db


def authorized(headers, key):
    secret = os.environ.get(key)
    return bool(
        secret
        and not headers.get("origin")
        and secrets.compare_digest(
            headers.get("authorization", "").encode(), f"Bearer {secret}".encode()
        )
    )


running = set()


async def progress(work):
    """Run work(emit). Yield ("draft", x) for each emit(x), then "done" or "failed".

    The work finishes even if the reader leaves, so a retry finds the saved answer.
    """
    queue = asyncio.Queue()

    async def run():
        try:
            result = await work(lambda draft: queue.put_nowait(("draft", draft)))
            queue.put_nowait(("done", result))
        except Exception as error:
            logging.getLogger("uvicorn.error").exception("Stream failed")
            queue.put_nowait(("failed", error))

    job = asyncio.create_task(run())
    running.add(job)
    job.add_done_callback(running.discard)
    kind = "draft"
    while kind == "draft":
        kind, value = await queue.get()
        yield kind, value


def trace(method, status, *, tool=None, evidence=None, resumed=None):
    path = os.environ.get("M1_TEST_TRACE")
    if path:
        event = {
            "method": method,
            "status": status,
            "tool": tool,
            "evidence": evidence,
            "resumed": resumed,
        }
        with open(path, "a") as stream:
            stream.write(
                json.dumps({k: v for k, v in event.items() if v is not None}) + "\n"
            )


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


Name = Annotated[str, Field(min_length=1, max_length=60)]


class Vehicle(Strict):
    year: Annotated[int, Field(strict=True, ge=1900, le=2099)] | None = None
    make: Name | None = None
    model: Name | None = None
    engine: Annotated[str, Field(pattern=r"^\d\.\d L$")] | None = None
    code: Annotated[str, Field(pattern=r"^[PBCU]\d{4}$")] | None = None
    platform: Literal["AD", "ADA", "other"] | None = None


class Facts(Vehicle):
    # What the driver is asking about, kept apart from the vehicle itself.
    system: Literal["brakes", "ignition", "all"] | None = None
    recalls: bool = False
    topic: Annotated[str, Field(pattern=r"^[a-z-]{2,20}$")] | None = None


class Query(Vehicle):
    year: Annotated[int, Field(strict=True, ge=1900, le=2099)]
    make: Literal["Hyundai"]
    model: Literal["Elantra"]
    code: Annotated[str, Field(pattern=r"^P\d{4}$")]


class RecallQuery(Strict):
    year: Annotated[int, Field(strict=True, ge=1900, le=2099)]
    make: Name
    model: Name
    system: Literal["brakes", "ignition"] | None = None

    @model_validator(mode="after")
    def listed(self):
        if not known(self.make, self.model):
            raise ValueError("Unknown vehicle")
        return self


class Recall(Strict):
    id: Annotated[str, Field(pattern=r"^TC-\d{7}$")]
    kind: Literal["recall"] = "recall"
    number: str
    market: Literal["CA"] = "CA"
    issued: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    system: Literal["brakes", "ignition", "other"]
    component: str = Field(min_length=1, max_length=60)
    text: str = Field(min_length=1, max_length=4000)
    url: str
    year: int
    make: Name
    model: Name
    applicability: Literal["model and year only"] = "model and year only"
    # Missing when no official Canadian page could be confirmed for the make.
    vinCheckUrl: str | None = None

    @model_validator(mode="after")
    def official_page(self):
        digits = self.id.removeprefix("TC-")
        if self.url != RECALL_PAGE + digits or self.number.replace("-", "") != digits:
            raise ValueError("Unexpected recall link")
        if not known(self.make, self.model):
            raise ValueError("Unknown vehicle")
        if self.vinCheckUrl != vin_check(self.make):
            raise ValueError("Unexpected VIN check link")
        return self


class RecallResults(Strict):
    recalls: list[Recall] = Field(max_length=MOST_RECALLS)
    dataDate: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class Evidence(Strict):
    id: str
    kind: Literal["bulletin"]
    title: str
    url: str
    page: int
    issued: str
    observedAt: str
    market: Literal["US"]
    applicability: Literal["conditional"]
    summary: str
    vehicle: dict
    codes: list[str]
    limits: list[str]
    usage: str

    @model_validator(mode="after")
    def reviewed_only(self):
        if self.model_dump() != SEED:
            raise ValueError("Unreviewed evidence")
        return self


class Results(Strict):
    bulletins: list[Evidence] = Field(max_length=1)


class Claim(Strict):
    description: str
    sourceIds: list[str] = Field(min_length=1)


class Note(Strict):
    """Original general guidance. It never claims to explain this car."""

    title: str
    causes: list[str] = Field(min_length=1, max_length=6)
    stop: str


Component = Literal[tuple(SCENES)]


class Scene(Strict):
    """One reviewed view of a generic part. It never claims to be the driver's car."""

    assembly: Literal[
        tuple(dict.fromkeys(view["assembly"] for view in SCENES.values()))
    ]
    focus: Component
    name: str
    text: str
    # Other parts worth a look, all in the same assembly.
    highlight: list[Component] = Field(default=[], max_length=3)
    illustrative: Literal[True] = True

    @model_validator(mode="after")
    def reviewed_only(self):
        view = self.model_dump(exclude={"illustrative", "highlight"})
        if view != SCENES[self.focus] or any(
            SCENES[h]["assembly"] != self.assembly for h in self.highlight
        ):
            raise ValueError("Unknown scene")
        return self


PartName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9 -]{1,39}$")]


class Offer(Strict):
    """One made-up offer. Money is whole cents. None means nobody knows."""

    seller: Annotated[str, Field(pattern=r"^Demo Store [A-Z]$")]
    sku: Annotated[str, Field(pattern=r"^DEMO-\d{2}[A-Z]$")]
    grade: Literal["Economy", "Standard", "Premium"]
    unit: Annotated[str, Field(max_length=40)]
    currency: Literal["CAD"] = "CAD"
    priceCents: Annotated[int, Field(strict=True, gt=0)]
    shippingCents: Annotated[int, Field(strict=True, ge=0)] | None = None
    condition: Literal["new", "used"]
    stock: Literal["in", "out", "unknown"]
    fit: Literal["verified", "uncertain", "incompatible"]
    demo: Literal[True] = True


class Listing(Strict):
    """What the catalogue holds for one part. Without a unit, it does not list the part."""

    part: PartName
    unit: str | None = None
    offers: list[Offer] = Field(default=[], max_length=10)


STORES = {
    "RockAuto": "https://www.rockauto.com/en/catalog/",
    "PartSource": "https://www.partsource.ca/search?q=",
    "Amazon.ca": "https://www.amazon.ca/s?k=",
}


class StoreLink(Strict):
    """A search page at a real store. We never read a price from it."""

    store: Literal[tuple(STORES)]
    url: Annotated[str, Field(max_length=300)]

    @model_validator(mode="after")
    def known_store(self):
        if not self.url.startswith(STORES[self.store]):
            raise ValueError("Unexpected store link")
        return self


class Quote(Listing):
    """Offers that can be compared, cheapest first."""

    links: list[StoreLink] = Field(min_length=1, max_length=len(STORES))

    @model_validator(mode="after")
    def comparable(self):
        if any(not usable(o, self.unit) for o in self.offers) or self.offers != sorted(
            self.offers, key=lambda o: o.priceCents
        ):
            raise ValueError("Offers cannot be compared")
        return self


def usable(offer, unit):
    return (offer.condition, offer.stock, offer.fit, offer.unit) == (
        "new",
        "in",
        "verified",
        unit,
    )


class Quotes(Strict):
    # As much of the car as the driver gave, such as "2017 Hyundai Elantra".
    car: Annotated[str, Field(max_length=130)] | None = None
    quotes: list[Quote] = Field(min_length=1, max_length=MOST_PARTS)
    demo: Literal[True] = True


City = Annotated[str, Field(pattern=r"^[^\W\d_][\w .,'’-]{1,59}$")]


class Shop(Strict):
    """One public map listing. Nobody has checked or rated it."""

    id: Annotated[str, Field(pattern=r"^(?:node|way|relation)/\d+$")]
    name: Annotated[str, Field(min_length=2, max_length=80)]
    address: Annotated[str, Field(max_length=120)] | None = None
    phone: Annotated[str, Field(pattern=r"^\d{3}-\d{3}-\d{4}$")] | None = None
    website: Annotated[str, Field(pattern=r"^https?://\S+$", max_length=200)] | None = (
        None
    )
    # Straight line from the city centre, or from the driver if they shared where they are.
    km: Annotated[float, Field(ge=0, le=50)]


class Near(Strict):
    """Where the driver is, to about 100 m. Used once to sort shops and never stored."""

    lat: Annotated[float, Field(ge=41, le=84)]
    lon: Annotated[float, Field(ge=-142, le=-52)]


class Place(Strict):
    city: City
    near: Near | None = None


class Shops(Strict):
    city: City
    measuredFrom: Literal["centre", "driver"] = "centre"
    # Empty when the city is not in our data. The map search still works.
    shops: list[Shop] = Field(max_length=MOST_SHOPS)
    dataDate: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    search: Annotated[str, Field(max_length=400)]

    @model_validator(mode="after")
    def closest_first(self):
        if not self.search.startswith(MAP_SEARCH):
            raise ValueError("Unexpected map link")
        if self.shops != sorted(self.shops, key=lambda s: s.km):
            raise ValueError("Shops out of order")
        return self


Service = Literal[tuple(CALENDAR["services"])]
ShopId = Annotated[str, Field(pattern=r"^(?:node|way|relation)/\d+$")]
ShopName = Annotated[str, Field(min_length=2, max_length=80)]
Zone = Literal[tuple(dict.fromkeys(CALENDAR["zones"].values()))]
# UTC seconds.
Instant = Annotated[int, Field(strict=True, gt=0, lt=2**33)]
# "any", or the date the driver asked for.
Day = Annotated[str, Field(pattern=r"^(?:any|\d{4}-\d{2}-\d{2})$")]


class Visit(Strict):
    """What the driver wants to book, as far as the chat says."""

    day: Day = "any"
    shop: ShopName | None = None
    service: Service | None = None


class Garage(Strict):
    """A real shop with invented free times, soonest first."""

    id: ShopId
    name: ShopName
    km: Annotated[float, Field(ge=0, le=50)]
    times: list[Instant] = Field(max_length=200)


class Booking(Strict):
    """A practice booking. The shop never hears about it."""

    id: UUID
    shop: ShopId
    name: ShopName
    city: Name
    zone: Zone
    service: Service
    starts: Instant
    demo: Literal[True] = True


class Times(Strict):
    city: City
    zone: Zone
    measuredFrom: Literal["centre", "driver"]
    garages: list[Garage] = Field(min_length=1, max_length=MOST_SHOPS + 1)
    # The shop the driver named, or its name if it is not in our list.
    picked: ShopId | None = None
    unlisted: ShopName | None = None
    # This chat's own bookings that are still ahead.
    yours: list[Booking] = Field(default=[], max_length=5)
    day: Day = "any"
    service: Service | None = None
    demo: Literal[True] = True


NEEDED = {
    "times": {"place"},
    # The page asks again for the free times after a booking.
    "refresh": {"shops"},
    "review": {"shop", "service", "starts"},
    "review-cancel": {"booking"},
    "confirm": {"review"},
    "cancel": {"review"},
}


class Appointment(Strict):
    """One step of a practice booking, with exactly the fields that step needs."""

    action: Literal[tuple(NEEDED)]
    place: Place | None = None
    # A shop the driver named, in their own words.
    named: ShopName | None = None
    shops: list[ShopId] | None = Field(
        default=None, min_length=1, max_length=MOST_SHOPS + 1
    )
    shop: ShopId | None = None
    service: Service | None = None
    starts: Instant | None = None
    booking: UUID | None = None
    review: Annotated[
        str, Field(max_length=1200, pattern=r"^[\w-]+\.[a-f0-9]{64}$")
    ] | (None) = None

    @model_validator(mode="after")
    def exact(self):
        given = {
            k
            for k in (
                "place",
                "shops",
                "shop",
                "service",
                "starts",
                "booking",
                "review",
            )
            if getattr(self, k) is not None
        }
        if given != NEEDED[self.action] or (self.named and self.action != "times"):
            raise ValueError("Unexpected fields")
        return self


class Owned(Appointment):
    owner: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Review(Strict):
    """What the driver is about to agree to. The token fits only this."""

    token: str
    action: Literal["confirm", "cancel"]
    booking: Booking
    expires: int


class Receipt(Strict):
    action: Literal["confirm", "cancel"]
    booking: Booking
    demo: Literal[True] = True


class Fresh(Strict):
    times: dict[ShopId, list[Instant]]
    yours: list[Booking] = Field(max_length=5)


class Outcome(Strict):
    """Exactly one of these."""

    times: Times | None = None
    # The shops' free times and this chat's bookings, after something changed.
    fresh: Fresh | None = None
    review: Review | None = None
    receipt: Receipt | None = None
    problem: Literal["taken", "expired", "limit", "unknown", "nowhere"] | None = None

    @model_validator(mode="after")
    def one(self):
        if sum(v is not None for v in self.__dict__.values()) != 1:
            raise ValueError("Expected one outcome")
        return self


class Step(Strict):
    """One stage of an answer, with nothing the driver wrote."""

    name: Annotated[str, Field(max_length=60)]
    ms: Annotated[int, Field(ge=0)]
    result: Annotated[str, Field(max_length=80)]


def step(name, started, result):
    return Step(name=name, ms=round((time.monotonic() - started) * 1000), result=result)


class Line(Strict):
    """One earlier message, with personal details already removed."""

    driver: bool
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    danger: bool = False
    # The parts opened in a 3D view with this message.
    show: list[Component] = Field(default=[], max_length=4)
    # The part this message said it cannot show yet.
    missing: str | None = Field(default=None, max_length=40)
    # The parts this message gave prices for, or would have if the car were known.
    prices: list[PartName] = Field(default=[], max_length=MOST_PARTS)
    # Set when the prices wait for the driver to name the car.
    waiting: bool = False
    # The city this message listed repair shops for, or "ask" if it asked for one.
    shops: City | None = None
    # Set when this message opened the practice calendar, or asked for the city first.
    book: Visit | None = None


class Draft(Strict):
    reply: str
    question: str | None
    recalls: list[str] = Field(max_length=MOST_RECALLS)
    danger: bool
    # Parts the model wants to show in 3D, the main one first.
    show: list[Component] = Field(default=[], max_length=4)
    # A short name for a view the library does not have yet.
    missing: Annotated[str, Field(pattern=r"^[a-z][a-z -]{1,39}$")] | None = None
    # Parts the driver wants to buy or know the price of.
    prices: list[PartName] = Field(default=[], max_length=MOST_PARTS)
    # The driver's city if they want a repair shop, or "ask" if it is not known.
    shops: City | None = None
    # Set when the driver wants to book.
    book: Visit | None = None


class Written(Draft):
    model: str


class SceneResult(Strict):
    scene: Scene
    steps: list[Step] = []


class PartsResult(Strict):
    offers: Quotes
    steps: list[Step] = []


class ShopsResult(Strict):
    found: Shops
    steps: list[Step] = []


class BookingResult(Strict):
    outcome: Outcome
    steps: list[Step] = []


class Finding(Strict):
    steps: list[Step] = []
    written: Written | None = None
    notes: list[str] = []
    possibleCauses: list[Claim]
    unknowns: list[str]
    mechanicQuestion: str
    componentIds: list[str]
    prices: list[PartName] = Field(default=[], max_length=MOST_PARTS)
    shops: City | None = None
    book: Visit | None = None
    sources: list[Evidence] = Field(max_length=1)
    guidance: Note | None = None
    recalls: list[Recall] = Field(default=[], max_length=MOST_RECALLS)

    @model_validator(mode="after")
    def citations(self):
        if {s for c in self.possibleCauses for s in c.sourceIds} != {
            r.id for r in self.sources
        }:
            raise ValueError("Citation mismatch")
        return self


class Turn(Strict):
    turnId: UUID
    text: str = Field(min_length=1, max_length=1000)
    locale: Literal["en-CA"]
    # Sent only after the driver allowed it in the browser.
    near: Near | None = None


class Text(Strict):
    type: Literal["text", "question"] = "text"
    text: str


class Source(Strict):
    type: Literal["source"] = "source"
    source: Evidence


class RecallBlock(Strict):
    type: Literal["recall"] = "recall"
    recall: Recall


class NoteBlock(Strict):
    type: Literal["note"] = "note"
    note: Note


class SceneBlock(Strict):
    type: Literal["scene"] = "scene"
    scene: Scene


class OffersBlock(Strict):
    type: Literal["offers"] = "offers"
    offers: Quotes


class ShopsBlock(Strict):
    type: Literal["shops"] = "shops"
    found: Shops


class BookingBlock(Strict):
    type: Literal["booking"] = "booking"
    times: Times


class Answer(Strict):
    turnId: UUID
    traceId: UUID = Field(default_factory=uuid4)
    status: Literal["completed", "partial", "needs_input", "unavailable"]
    urgency: Literal["urgent", "unknown"] = "unknown"
    # Set when an AI model wrote the text.
    model: str | None = None
    blocks: list[
        Text
        | Source
        | RecallBlock
        | NoteBlock
        | SceneBlock
        | OffersBlock
        | ShopsBlock
        | BookingBlock
    ] = Field(min_length=1)
    taskId: UUID | None = None
    # Set when the reply asks for the city, so the page can offer to find it.
    needs: Literal["city"] | None = None
    # How the answer was made, for the activity panel.
    steps: list[Step] = []
