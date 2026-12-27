"""The Shops agent, its map listings and when they may be shown."""

import json
import re
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from ingest import shops as shops_import
from ingest.shops import build, phone, website
from services import a2a
from services.common import (
    CITIES,
    MAP_SEARCH,
    REVISION,
    SHOP_TOOL,
    Answer,
    Facts,
    Shop,
    Shops,
    Text,
    Turn,
)
from services.coordinator import remember
from services.launch import stack
from services.listings import FILE, closest
from services.policy import town, wants_shop
from services.writer import RULES, parse
from tests.test_recalls import ask, words
from tests.test_writer import GOOD, running

BELOW = (
    "The shops below are not rated, so call first. Tell them when the noise happens."
)


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    with running(tmp_path_factory.mktemp("shops") / "trace.jsonl") as (config, groq):
        yield config, groq


@pytest.fixture
def chat(shared):
    config, groq = shared
    groq.reset()

    def says(**changes):
        groq.plan = lambda model: (200, GOOD | {"question": None} | changes)

    return config, groq, says


def lists(answer):
    return [b["found"] for b in answer["blocks"] if b["type"] == "shops"]


def test_A16_the_listings_are_real_dated_and_credited():
    assert FILE["licence"] == "ODbL 1.0"
    assert "OpenStreetMap" in FILE["attribution"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", FILE["dataDate"])
    for city in CITIES:
        shops = closest((city["lat"], city["lon"]))
        assert shops, city["name"]
        assert all(s.phone or s.website for s in shops)
        assert town(city["name"]) is city
        assert city["name"] in RULES


def test_the_import_keeps_only_shops_a_driver_can_reach():
    def item(n, name, **tags):
        return {
            "type": "node",
            "id": n,
            "lat": 43.65,
            "lon": -79.38,
            "tags": {"name": name, "phone": "+1 416 555 0123"} | tags,
        }

    good = item(1, "Near Garage")
    text = build(
        [
            good,
            # Two cities can both find the same shop.
            good,
            item(4, "No Contact", phone=""),
            item(5, "Speedy Glass"),
            item(6, "Trusty Auto"),
            item(7, "Closed Garage", **{"disused:shop": "car_repair"}),
        ],
        "2026-12-26",
    )
    found = json.loads(text)["shops"]
    assert [s["name"] for s in found] == ["Near Garage", "Trusty Auto"]
    assert found[0]["phone"] == "416-555-0123"
    assert phone("12345") is None
    assert website("javascript:alert(1)") is None
    assert website("shop.example.ca") == "https://shop.example.ca"


def test_the_import_goes_back_for_a_busy_city(tmp_path, monkeypatch):
    asked, target = [], tmp_path / "shops.json"
    data = {"elements": [], "osm3s": {"timestamp_osm_base": "2026-12-26T00:00:00Z"}}

    def fetch(web, city):
        asked.append(city["name"])
        return data if asked.count(city["name"]) > 1 or city != CITIES[0] else None

    monkeypatch.setattr(shops_import, "fetch", fetch)
    monkeypatch.setattr(shops_import.time, "sleep", lambda s: None)
    shops_import.main(target)
    assert asked == [c["name"] for c in CITIES] + [CITIES[0]["name"]]
    assert json.loads(target.read_text())["dataDate"] == "2026-12-26"
    # If a city never answers, the old file stays as it is.
    monkeypatch.setattr(shops_import, "fetch", lambda web, city: None)
    with pytest.raises(SystemExit):
        shops_import.main(target)
    assert "2026-12-26" in target.read_text()


def test_a_shared_location_sorts_by_distance_from_the_driver(chat):
    config, groq, says = chat
    says(shops="Toronto")
    scarborough = {"lat": 43.773, "lon": -79.258}

    def found(near):
        with httpx.Client(base_url=config["url"], trust_env=False) as client:
            token = client.post("/v1/sessions").json()["token"]
            turn = {
                "turnId": str(uuid4()),
                "text": "find a mechanic in Toronto",
                "locale": "en-CA",
            }
            answer = client.post(
                "/v1/chat",
                json=turn | ({"near": near} if near else {}),
                headers={"Authorization": "Bearer " + token},
            )
            return answer

    (centre,) = lists(found(None).json())
    (near,) = lists(found(scarborough).json())
    assert (centre["measuredFrom"], near["measuredFrom"]) == ("centre", "driver")
    here = (scarborough["lat"], scarborough["lon"])
    assert [s["id"] for s in near["shops"]] == [s.id for s in closest(here)]
    assert near["shops"] != centre["shops"]
    assert near["shops"][0]["km"] < 5
    # The AI never learns where the driver is.
    assert "43.77" not in groq.sent() and "79.25" not in groq.sent()
    # Someone in Halifax who asks about Toronto gets Toronto, from its centre.
    (away,) = lists(found({"lat": 44.65, "lon": -63.57}).json())
    assert away["shops"] == centre["shops"]
    assert found({"lat": 0, "lon": 0}).status_code == 400


def test_a_location_is_never_stored():
    turn = Turn(
        turnId=uuid4(),
        text="hi",
        locale="en-CA",
        near={"lat": 43.773, "lon": -79.258},
    )
    answer = Answer(turnId=turn.turnId, status="completed", blocks=[Text(text="Hi.")])
    assert "43.77" not in remember(Facts(), [], turn, answer)


def test_city_names_are_understood():
    for text in ("st. johns, NL", "Saint John's", "St John’s"):
        assert town(text)["name"] == "St. John's"
    assert town("Montréal") is town("montreal")
    assert town("Kelowna") is None


def test_the_model_names_the_city_and_our_code_adds_the_list(chat):
    config, groq, says = chat
    says(shops="Halifax", reply=BELOW)
    answer = ask(config, "my brakes grind, find me a mechanic in halifax")
    (found,) = lists(answer)
    assert found["city"] == "Halifax, NS"
    assert "needs" not in answer
    assert 1 <= len(found["shops"]) <= 6
    assert found["search"].startswith(MAP_SEARCH)
    assert "shops below" in words(answer)
    assert [s["name"] for s in answer["steps"]][-2:] == [
        "Shops agent (A2A)",
        "Map listings (MCP)",
    ]
    # The model never sees a listing.
    assert found["shops"][0]["name"] not in groq.sent()


def test_the_city_is_asked_for_and_never_guessed(chat):
    config, groq, says = chat
    says(shops="ask", reply=BELOW)
    first = ask(config, "find me a mechanic")
    assert not lists(first)
    assert first["blocks"][-1] == {
        "type": "question",
        "text": "Which city are you in?",
    }
    assert "below" not in words(first)
    # The page may offer to find the city.
    assert first["needs"] == "city"
    groq.plan = lambda model: (
        200,
        GOOD | {"shops": "Calgary" if len(groq.seen) > 1 else "ask"},
    )
    groq.seen.clear()
    assert lists(ask(config, "find me a mechanic", "calgary"))
    assert "SHOPS: ask" in groq.seen[-1][1]["messages"][2]["content"]


def test_another_city_gets_a_map_search(chat):
    config, _, says = chat
    says(shops="Kelowna, BC")
    (found,) = lists(ask(config, "mechanic in Kelowna BC?"))
    assert found["shops"] == []
    assert found["search"] == MAP_SEARCH + "car+repair+Kelowna%2C+BC"


def test_a_first_danger_message_shows_no_shops(chat):
    config, _, says = chat
    says(shops="Toronto", danger=True, reply=BELOW)
    answer = ask(config, "no brakes! mechanic in toronto?")
    assert answer["urgency"] == "urgent"
    assert not lists(answer)
    assert "tow truck" in words(answer)
    assert lists(ask(config, "no brakes!", "mechanic in toronto?"))


def test_the_city_can_be_asked_for_under_a_warning(chat):
    config, groq, says = chat
    says(shops="ask", danger=True, question="Which city are you in?")
    answer = ask(config, "no brakes! find me a mechanic")
    assert answer["urgency"] == "urgent"
    assert answer["needs"] == "city"
    ask(config, "no brakes! find me a mechanic", "Toronto")
    assert "already seen the warning" in groq.seen[-1][1]["messages"][-2]["content"]


def test_prices_and_shops_come_together(chat):
    config, _, says = chat
    told = "The prices below are made up. The shops below are not rated, so call first."
    says(shops="Toronto", prices=["brake pads"], reply=told)
    answer = ask(config, "2017 Hyundai Elantra pads price and a shop in Toronto")
    assert [b["type"] for b in answer["blocks"]] == ["text", "offers", "shops"]
    assert told in words(answer)
    # Only the sentence about the list that is missing changes.
    says(shops="Toronto", prices=["brake pads"], reply=told)
    answer = ask(config, "pads price and a shop in Toronto")
    assert "shops below" in words(answer)
    assert "prices below" not in words(answer)


def test_only_a_plain_city_name_is_used():
    def city(line):
        return parse(f"DANGER: no\nHi.\nQUESTION: none\nRECALLS: none\n{line}").shops

    assert city("SHOPS: St. John's, NL") == "St. John's, NL"
    assert city("SHOPS: Québec City") == "Québec City"
    assert city("SHOPS: Ask") == "ask"
    assert city("SHOPS: none") is None
    assert city("") is None
    assert city("SHOPS: https://x.test/<b>") is None


def test_unexpected_links_and_order_are_rejected():
    far, near = (
        {"id": f"node/{n}", "name": "Garage", "km": km} for n, km in ((1, 3), (2, 1))
    )
    good = {"city": "Toronto", "dataDate": "2026-12-26", "search": MAP_SEARCH + "x"}
    assert Shops(**good, shops=[near, far])
    for change in ({"shops": [far, near]}, {"shops": [], "search": "https://x.test"}):
        with pytest.raises(ValidationError):
            Shops(**(good | change))
    with pytest.raises(ValidationError):
        Shop(**near, website="javascript:alert(1)")


def test_backup_without_the_model():
    assert wants_shop("find me a mechanic near me", []) == "ask"
    assert wants_shop("any good garage in Montréal?", []) == "Montréal"
    assert wants_shop("I live in Toronto and my brakes squeal", []) is None
    with stack(test=True) as config:
        first = ask(config, "Can you find me a mechanic?")
        assert "Which city" in words(first)
        assert lists(ask(config, "Can you find me a mechanic?", "Toronto"))
        assert not lists(ask(config, "My brakes failed, find a mechanic in Toronto"))

        # Each side needs its own key.
        body = a2a.shops_message(uuid4(), uuid4(), "Toronto").model_dump(
            mode="json", exclude_none=True
        )
        headers = {"A2A-Version": "1.0", "x-owner": "a" * 64}
        call = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": SHOP_TOOL, "arguments": {"place": {"city": "Toronto"}}},
        }
        registry = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": REVISION,
        }
        with httpx.Client(base_url=config["shops"], trust_env=False) as client:
            for key, status in (("pkey", 403), ("mkey", 403), ("rkey", 200)):
                auth = {"Authorization": "Bearer " + config[key]}
                sent = client.post("/a2a", json=body, headers=headers | auth)
                assert sent.status_code == status
            for key, status in (("rkey", 403), ("mkey", 200)):
                auth = {"Authorization": "Bearer " + config[key]}
                sent = client.post("/mcp", json=call, headers=registry | auth)
                assert sent.status_code == status


def test_the_answer_survives_without_the_shops_agent(tmp_path):
    with running(tmp_path / "trace.jsonl", without_shops=True) as (config, groq):
        groq.plan = lambda model: (200, GOOD | {"shops": "Toronto"})
        answer = ask(config, "find a mechanic in Toronto")
        assert "low refrigerant" in words(answer)
        assert "shop list is unavailable" in words(answer)
