"""The Parts agent, its demo catalogue and when prices may be shown."""

from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from services import a2a
from services.common import (
    CATALOGUE,
    OFFER_TOOL,
    REVISION,
    SCENES,
    Facts,
    Offer,
    Quote,
    StoreLink,
    usable,
)
from services.launch import stack
from services.parts import compare, links
from services.policy import sold, wants_prices
from services.writer import RULES, parse
from tests.test_recalls import ask, words
from tests.test_writer import GOOD, running

ELANTRA = "2017 Hyundai Elantra"


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    with running(tmp_path_factory.mktemp("parts") / "trace.jsonl") as (config, groq):
        yield config, groq


@pytest.fixture
def chat(shared):
    config, groq = shared
    groq.reset()

    def says(**changes):
        groq.plan = lambda model: (200, GOOD | {"question": None} | changes)

    return config, groq, says


def offers(answer):
    return [b["offers"] for b in answer["blocks"] if b["type"] == "offers"]


def offer(letter="A", price=5600, **changes):
    return Offer(
        **{
            "seller": f"Demo Store {letter}",
            "sku": f"DEMO-01{letter}",
            "grade": "Standard",
            "unit": "set of 4",
            "priceCents": price,
            "condition": "new",
            "stock": "in",
            "fit": "verified",
        }
        | changes
    )


def test_A14_only_comparable_offers_are_ranked():
    a, b = offer("A", 5600), offer("B", 6400)
    others = [
        offer("C", 3800, fit="uncertain"),
        offer("D", 3000, stock="out"),
        offer("E", 3000, stock="unknown"),
        offer("F", 3000, condition="used"),
        offer("G", 3000, unit="one pad"),
    ]
    assert compare([b, *others, a], "set of 4") == [a, b]
    # Unknown shipping stays unknown and changes nothing.
    assert a.shippingCents is None
    store = links((None, None, None), "brake pads")
    for wrong in ([b, a], [a, others[0]]):
        with pytest.raises(ValidationError):
            Quote(part="brake pads", unit="set of 4", offers=wrong, links=store)


def test_the_catalogue_is_marked_as_made_up():
    for name, part in CATALOGUE.items():
        listed = [Offer(**o) for o in part["offers"]]
        assert all(o.demo and o.seller.startswith("Demo Store") for o in listed)
        good = [o for o in listed if usable(o, part["unit"])]
        # Every part has something to compare and something to leave out.
        assert 2 <= len(good) < len(listed)
        assert sold(name) == name
        assert name in RULES


def test_links_go_only_to_known_stores():
    found = {x.store: x.url for x in links((2020, "Land Rover", "Range Rover"), "tire")}
    assert found == {
        "RockAuto": "https://www.rockauto.com/en/catalog/land+rover,2020,range+rover",
        "PartSource": "https://www.partsource.ca/search?q=2020+Land+Rover+Range+Rover+tire",
        "Amazon.ca": "https://www.amazon.ca/s?k=2020+Land+Rover+Range+Rover+tire",
    }
    # Its page needs the whole car.
    assert "RockAuto" not in [x.store for x in links((None, "Kia", None), "tire")]
    with pytest.raises(ValidationError):
        StoreLink(store="RockAuto", url="https://example.org/")


def test_the_model_names_the_parts_and_our_code_adds_the_table(chat):
    config, groq, says = chat
    says(prices=["brake pads", "brake rotor"], show=["pads"])
    answer = ask(config, f"brake job cost for my {ELANTRA}?")
    kinds = [b["type"] for b in answer["blocks"]]
    assert kinds[-2:] == ["scene", "offers"]
    (found,) = offers(answer)
    assert found["car"] == ELANTRA
    assert found["demo"] is True
    assert [q["part"] for q in found["quotes"]] == ["brake pads", "brake rotor"]
    for quote in found["quotes"]:
        prices = [o["priceCents"] for o in quote["offers"]]
        assert len(prices) >= 3
        assert prices == sorted(prices)
        assert len(quote["links"]) == 3
    assert any("shippingCents" not in o for o in found["quotes"][0]["offers"])
    names = [s["name"] for s in answer["steps"]]
    assert names[-4:] == [
        "Visualization agent (A2A)",
        "Scene registry (MCP)",
        "Parts agent (A2A)",
        "Demo catalogue (MCP)",
    ]
    assert "PRICES" not in words(answer)
    # The model is told the names, never the amounts.
    assert "Demo Store" not in groq.sent()


def test_the_car_is_asked_for_once(chat):
    config, groq, says = chat
    says(prices=["battery"])
    first = ask(config, "how much is a battery?")
    assert not offers(first)
    assert first["blocks"][-1]["type"] == "question"
    says(prices=["battery"], question="What car is it for?")
    assert words(ask(config, "how much is a battery?")).count("?") == 1
    (found,) = offers(ask(config, "how much is a battery?", ELANTRA))
    assert found["car"] == ELANTRA
    assert "PRICES: battery" in groq.seen[-1][1]["messages"][2]["content"]
    # A driver who does not know still gets an answer.
    (found,) = offers(ask(config, "how much is a battery?", "I don't know"))
    assert "car" not in found
    # A question about another car asks again.
    says(prices=["battery"])
    assert not offers(ask(config, f"{ELANTRA} battery price?", "and a Honda Civic?"))


def test_an_unlisted_part_gets_links_and_no_table(chat):
    config, _, says = chat
    says(prices=["turbocharger"])
    ((quote,),) = [x["quotes"] for x in offers(ask(config, f"{ELANTRA} turbo price?"))]
    assert quote["part"] == "turbocharger"
    assert quote["offers"] == []
    assert "turbocharger" in quote["links"][-1]["url"]


def test_danger_never_shows_prices(chat):
    config, _, says = chat
    says(prices=["brake pads"], danger=True)
    answer = ask(config, f"{ELANTRA} pedal sinks, price of pads?")
    assert answer["urgency"] == "urgent"
    assert not offers(answer)
    assert "make, model" not in words(answer)


def test_only_plain_part_names_are_used():
    def prices(line):
        return parse(f"DANGER: no\nHi.\nQUESTION: none\nRECALLS: none\n{line}").prices

    assert prices("PRICES: Brake pads, brake_rotor.") == ["brake pads", "brake rotor"]
    assert prices("PRICES: none") == prices("") == []
    assert prices("PRICES: https://x.test/, <b>, a, b2, c3, d4, e5") == [
        "b2",
        "c3",
        "d4",
    ]


def test_backup_without_the_model():
    assert wants_prices("How much are front brake-pads?", []) == ["brake pads"]
    assert wants_prices("cost of coil springs and tires", []) == ["coil spring", "tire"]
    assert wants_prices("my brake pads squeal", []) == []
    with stack(test=True) as config:
        (found,) = offers(ask(config, f"How much are pads for my {ELANTRA}?"))
        assert found["quotes"][0]["part"] == "brake pads"
        assert offers(ask(config, "How much is a battery?", ELANTRA))
        other = ask(config, "How much is a turbocharger?")
        assert "Name the part" in words(other)
        assert not offers(ask(config, "My brakes failed. How much are brake pads?"))

        # Each side needs its own key.
        body = a2a.parts_message(uuid4(), uuid4(), ["tire"], Facts()).model_dump(
            mode="json", exclude_none=True
        )
        headers = {"A2A-Version": "1.0", "x-owner": "a" * 64}
        call = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": OFFER_TOOL, "arguments": {"part": "tire"}},
        }
        registry = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": REVISION,
        }
        with httpx.Client(base_url=config["parts"], trust_env=False) as client:
            for key, status in (("vkey", 403), ("okey", 403), ("pkey", 200)):
                auth = {"Authorization": "Bearer " + config[key]}
                sent = client.post("/a2a", json=body, headers=headers | auth)
                assert sent.status_code == status
            for key, status in (("pkey", 403), ("okey", 200)):
                auth = {"Authorization": "Bearer " + config[key]}
                sent = client.post("/mcp", json=call, headers=registry | auth)
                assert sent.status_code == status


def test_A11_the_rest_of_the_answer_survives_without_the_parts_agent(tmp_path):
    with running(tmp_path / "trace.jsonl", without_parts=True) as (config, groq):
        groq.plan = lambda model: (
            200,
            GOOD | {"prices": ["brake pads"], "show": ["pads"]},
        )
        answer = ask(config, f"{ELANTRA} brake pads price?")
        assert "low refrigerant" in words(answer)
        assert "Prices are unavailable" in words(answer)
        assert "scene" in [b["type"] for b in answer["blocks"]]
        assert not offers(answer)


def test_a_warned_driver_can_still_ask_for_a_price(chat):
    config, groq, says = chat
    told = "The prices below are examples made up for this demo. Look for a part that matches your engine."
    first, price = (
        "blue smoke and I smell fuel",
        f"how much is a valve for my {ELANTRA}?",
    )
    says(danger=True, prices=["engine valve"], reply=told)
    # The first warning stands alone, and nothing points to a table that is not there.
    answer = ask(config, f"{ELANTRA}. {first}. Price of a valve?")
    assert not offers(answer)
    assert "below" not in words(answer)
    # Even if the model repeats the warning, the prices now follow it.
    answer = ask(config, first, price)
    assert answer["urgency"] == "urgent"
    ((quote,),) = [x["quotes"] for x in offers(answer)]
    assert quote["part"] == "engine valve"
    assert "prices below" in words(answer)
    assert '"warned":true' in groq.seen[-1][1]["messages"][-2]["content"]


def test_a_reply_never_promises_prices_that_are_not_there(chat):
    config, _, says = chat
    told = "The prices below are examples made up for this demo. Look for a part that matches."
    says(prices=["battery"], reply=told)
    first = ask(config, "how much is a battery?")
    assert not offers(first)
    assert "below" not in words(first)
    assert "depends on your car" in words(first)
    says(prices=["turbocharger"], reply=told)
    assert "no example prices" in words(ask(config, f"{ELANTRA} turbo price?"))


def test_every_3d_part_that_can_be_bought_has_a_price():
    for part, view in SCENES.items():
        if part not in ("wheel", "engine", "brake_piston"):
            names = (part.replace("_", " "), view["name"].lower())
            assert any(map(sold, names)), part
