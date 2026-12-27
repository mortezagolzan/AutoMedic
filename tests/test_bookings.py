"""Practice bookings: real shops, invented times and one click per action."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest

from services import bookings
from services.common import CALENDAR, Visit
from services.launch import stack
from services.listings import FILE, LISTED, closest
from services.writer import FORBIDDEN, parse
from tests.test_recalls import ask, words
from tests.test_writer import GOOD, running

BELOW = "This is only for practice. Choose a shop and one of the times below."
TORONTO = [s.id for s in closest((43.6532, -79.3832))]
LOCAL = ZoneInfo("America/Toronto")


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    trace = tmp_path_factory.mktemp("bookings") / "trace.jsonl"
    with running(trace) as (config, groq):
        yield config, groq


class Driver:
    """One chat, using the same requests as the page's buttons."""

    def __init__(self, config):
        self.http = httpx.Client(base_url=config["url"], trust_env=False, timeout=15)
        token = self.http.post("/v1/sessions").raise_for_status().json()["token"]
        self.http.headers["Authorization"] = "Bearer " + token

    def do(self, action, /, **fields):
        answer = self.http.post(f"/v1/appointments/{action}", json=fields)
        return answer.status_code, answer.json()

    def fresh(self):
        return self.do("refresh", shops=TORONTO)[1]["fresh"]

    def free(self, shop=0):
        return self.fresh()["times"][TORONTO[shop]]

    def slot(self, shop=0, n=0):
        return {
            "shop": TORONTO[shop],
            "starts": self.free(shop)[n],
            "service": "Brake problem",
        }

    def review(self, **slot):
        status, found = self.do("review", **slot)
        assert status == 200, found
        return found["review"]["token"]


@pytest.fixture
def driver(shared):
    return Driver(shared[0])


def calendars(answer):
    return [b["times"] for b in answer["blocks"] if b["type"] == "booking"]


def test_the_model_opens_the_calendar_with_the_problem_and_never_sees_it(shared):
    config, groq = shared
    groq.reset()
    groq.plan = lambda model: (
        200,
        GOOD
        | {
            "book": "2027-01-05 | any | brake problem",
            "shops": "Toronto",
            "reply": BELOW,
        },
    )
    answer = ask(config, "my brakes grind, can I get in on the 5th in Toronto?")
    (times,) = calendars(answer)
    assert (times["day"], times["service"]) == ("2027-01-05", "Brake problem")
    assert (times["city"], times["zone"]) == ("Toronto, ON", "America/Toronto")
    assert [g["id"] for g in times["garages"]] == TORONTO
    # The calendar lists the shops, so there is no second list of them.
    assert not [b for b in answer["blocks"] if b["type"] == "shops"]
    assert "times below" in words(answer)
    assert times["garages"][0]["name"] not in groq.sent()
    assert '\\"today\\"' in groq.sent()


def test_the_city_is_asked_for_once_and_the_booking_goes_on(shared):
    config, groq = shared
    groq.reset()
    plans = [
        {"book": "any | any | Oil change", "shops": "ask", "reply": BELOW},
        # The model may forget the booking when it hears the city.
        {"shops": "Halifax"},
        # Later it may forget the city.
        {"book": "any | any | none", "shops": "ask", "question": None},
    ]
    groq.plan = lambda model: (200, GOOD | plans[len(groq.seen) - 1])
    first = ask(config, "book an oil change")
    assert first["needs"] == "city"
    assert not calendars(first)
    assert "once I know your city" in words(first)
    groq.seen.clear()
    (times,) = calendars(ask(config, "book an oil change", "Halifax"))
    assert (times["zone"], times["service"]) == ("America/Halifax", "Oil change")
    groq.seen.clear()
    last = ask(config, "book an oil change", "Halifax", "show the times again")
    assert calendars(last)[0]["city"] == "Halifax, NS"
    assert "needs" not in last
    assert "BOOK: any | any | Oil change" in groq.sent()


def test_a_shop_the_driver_names_comes_first(shared):
    config, groq = shared
    groq.reset()
    far = closest((43.6532, -79.3832), 40, None)[60]

    def opened(name, city="Toronto"):
        groq.plan = lambda model: (
            200,
            GOOD | {"book": f"any | {name} | none", "shops": city},
        )
        return ask(config, "book me in")

    (times,) = calendars(opened(far.name.upper()))
    assert LISTED[times["picked"]]["name"].lower() == far.name.lower()
    assert times["garages"][0]["id"] == times["picked"]
    assert "service" not in times
    (times,) = calendars(opened("Nobody Knows This Garage"))
    assert times["unlisted"] == "Nobody Knows This Garage"
    assert [g["id"] for g in times["garages"]] == TORONTO
    assert "no shops listed for Kelowna" in words(opened("any", "Kelowna"))


def test_a_first_danger_message_opens_no_calendar(shared):
    config, groq = shared
    groq.reset()
    groq.plan = lambda model: (
        200,
        GOOD
        | {
            "book": "any | any | Brake problem",
            "shops": "Toronto",
            "danger": True,
            "reply": BELOW + " " + GOOD["reply"],
        },
    )
    answer = ask(config, "no brakes, book me in")
    assert answer["urgency"] == "urgent"
    assert not calendars(answer)
    assert "Booking can wait" in words(answer)
    assert calendars(ask(config, "no brakes", "book me in"))


def test_only_known_values_are_used():
    def book(line):
        return parse(f"DANGER: no\n{line}\nHi.\nQUESTION: none\nRECALLS: none").book

    assert book("BOOK: 2027-01-05 | Don's Auto | oil change") == Visit(
        day="2027-01-05", shop="Don's Auto", service="Oil change"
    )
    assert book("BOOK: next Tuesday | any | Free money") == Visit()
    assert book("BOOK: any | Toronto | none") == Visit()
    assert book("BOOK: 2027-02-31") == Visit()
    assert book("BOOK: any") == Visit()
    assert book("BOOK: none") is None
    assert book("BOOK: none | none | none") is None
    assert book("") is None


def test_the_model_cannot_claim_a_booking():
    assert FORBIDDEN.search("I've booked you in for Tuesday.")
    assert FORBIDDEN.search("You're booked.")
    assert not FORBIDDEN.search("Nothing is booked until you press the button.")


def test_A17_shops_keep_local_hours_when_the_clocks_change():
    # Clocks go forward on 14 March 2027.
    now = datetime(2027, 3, 11, 12, tzinfo=LOCAL).timestamp()
    for shop in TORONTO:
        times = [datetime.fromtimestamp(t, LOCAL) for t in bookings.openings(shop, now)]
        assert len({t.utcoffset() for t in times}) == 2
        # 12 and 19 March are both Fridays.
        days = [[f"{t:%H:%M}" for t in times if t.day == day] for day in (12, 19)]
        assert days[0] == days[1]


def test_every_listed_shop_has_a_local_time_zone():
    zones = {bookings.zone(bookings.home(s["id"])).key for s in FILE["shops"]}
    assert zones <= set(CALENDAR["zones"].values())
    assert {"America/St_Johns", "America/Vancouver"} <= zones


def test_a_confirmed_time_is_gone_for_everyone(shared, driver):
    config, _ = shared
    slot = driver.slot()
    token = driver.review(**slot)
    # A review alone writes nothing.
    assert slot["starts"] in driver.free()
    status, found = driver.do("confirm", review=token)
    receipt = found["receipt"]
    assert (status, receipt["action"]) == (200, "confirm")

    other = Driver(config).fresh()
    assert slot["starts"] not in other["times"][TORONTO[0]]
    assert other["yours"] == []
    assert [b["id"] for b in driver.fresh()["yours"]] == [receipt["booking"]["id"]]


def test_A18_the_same_click_twice_gives_one_booking(shared, driver):
    token = driver.review(**driver.slot(1))
    with ThreadPoolExecutor(2) as pool:
        sent = list(pool.map(lambda _: driver.do("confirm", review=token), range(2)))
    assert [s for s, _ in sent] == [200, 200]
    assert len({f["receipt"]["booking"]["id"] for _, f in sent}) == 1
    assert len(driver.fresh()["yours"]) == 1


def test_A19_only_one_driver_gets_a_time(shared, driver):
    config = shared[0]
    rival, slot = Driver(config), driver.slot(2)
    reviews = [(d, d.review(**slot)) for d in (driver, rival)]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda r: r[0].do("confirm", review=r[1]), reviews))
    assert sorted(s for s, _ in results) == [200, 409]
    assert [f["problem"] for _, f in results if "problem" in f] == ["taken"]
    # The loser gets no other time by surprise, and can no longer review this one.
    loser = [d for (d, _), (s, _) in zip(reviews, results, strict=True) if s == 409][0]
    assert loser.fresh()["yours"] == []
    assert loser.do("review", **slot) == (409, {"problem": "taken"})


def test_A20_cancelling_needs_its_own_review_and_the_same_chat(shared, driver):
    slot = driver.slot(0, 1)
    made = driver.review(**slot)
    booking = driver.do("confirm", review=made)[1]["receipt"]["booking"]["id"]
    stranger = Driver(shared[0])
    assert stranger.do("review-cancel", booking=booking)[1] == {"problem": "unknown"}
    assert driver.do("cancel", review=made)[1] == {"problem": "expired"}
    token = driver.do("review-cancel", booking=booking)[1]["review"]["token"]
    assert stranger.do("cancel", review=token)[1] == {"problem": "expired"}
    assert driver.do("confirm", review=token)[1] == {"problem": "expired"}
    first, again = (driver.do("cancel", review=token) for _ in range(2))
    assert first == again
    assert first[1]["receipt"]["action"] == "cancel"
    # The time is free again, and the old review cannot take it back.
    assert slot["starts"] in stranger.free()
    assert driver.do("confirm", review=made)[1] == {"problem": "expired"}


def test_a_chat_can_hold_two_bookings(driver):
    for n in (2, 3):
        assert driver.do("confirm", review=driver.review(**driver.slot(0, n)))[0] == 200
    assert driver.do("review", **driver.slot(0, 4))[1] == {"problem": "limit"}


def test_bad_requests_are_refused_without_repeating_them(shared, driver):
    slot = driver.slot()
    token = driver.review(**slot)
    bad = [
        ("review", slot | {"shop": "Real Garage"}),
        ("review", slot | {"email": "a@b.ca"}),
        ("review", slot | {"service": "Free money"}),
        ("confirm", {"review": token, "extra": 1}),
        ("confirm", {}),
        ("refresh", {"action": "confirm", "review": token}),
    ]
    for action, fields in bad:
        status, found = driver.do(action, **fields)
        assert (status, found) == (400, {"detail": "Invalid request"}), fields
    changed = token[:-1] + ("0" if token[-1] != "0" else "1")
    assert driver.do("confirm", review=changed)[1] == {"problem": "expired"}
    odd = slot | {"starts": slot["starts"] + 60}
    assert driver.do("review", **odd)[1] == {"problem": "taken"}
    assert driver.do("review", **slot | {"shop": "node/1"})[1] == {"problem": "unknown"}
    assert driver.do("delete")[0] == 422
    assert driver.do("times", place={"city": "Toronto"})[0] == 422
    with httpx.Client(base_url=shared[0]["url"], trust_env=False) as nobody:
        assert nobody.post("/v1/appointments/refresh", json={}).status_code == 401


def test_an_old_review_expires():
    owner = "a" * 64
    booking = bookings.booked(
        uuid4(), TORONTO[0], "Oil change", int(time.time()) + 9000
    )
    old = bookings.seal("confirm", owner, booking, int(time.time()) - 1)
    assert bookings.unseal(old, "confirm", owner)[0] == booking

    asked = bookings.Owned(action="confirm", owner=owner, review=old)
    assert asyncio.run(bookings.confirm(asked)).problem == "expired"


def test_the_answer_survives_without_the_shops_agent(tmp_path):
    with running(tmp_path / "t.jsonl", without_shops=True) as (config, groq):
        groq.plan = lambda model: (200, GOOD | {"book": "any", "shops": "Toronto"})
        assert "calendar is unavailable" in words(ask(config, "book me in"))
        assert Driver(config).do("refresh", shops=TORONTO)[0] == 503


def test_backup_without_the_model(tmp_path):
    with stack(test=True) as config:
        assert ask(config, "I want to book an appointment")["needs"] == "city"
        asked = ("I want to book an appointment", "Toronto")
        (times,) = calendars(ask(config, *asked))
        assert "service" not in times
        assert calendars(ask(config, "book an appointment in Halifax"))
