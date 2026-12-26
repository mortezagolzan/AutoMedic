"""A07 and the recall rules, through the real services."""

import json
import sqlite3
from contextlib import closing
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from ingest.corpus import find_recalls
from services.common import MOST_RECALLS, RECALL_PAGE, RECALL_TOOL, ROOT, Facts, Recall
from services.launch import stack
from services.policy import extract
from services.storage import build, memory, seed
from services.vehicles import vin_check

VIN = "KMHD84LF5HU123456"
ELANTRA = {"2017-193", "2017-055", "2016-174"}


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    trace = tmp_path_factory.mktemp("recalls") / "trace.jsonl"
    with stack(test=True, trace=trace) as config:
        yield config | {"trace": trace}


def ask(config, *turns):
    with httpx.Client(base_url=config["url"], trust_env=False, timeout=10) as client:
        token = client.post("/v1/sessions").raise_for_status().json()["token"]
        for text in turns:
            answer = client.post(
                "/v1/chat",
                headers={"Authorization": "Bearer " + token},
                json={"turnId": str(uuid4()), "text": text, "locale": "en-CA"},
            )
        return answer.raise_for_status().json()


def recalls(answer):
    return [b["recall"] for b in answer["blocks"] if b["type"] == "recall"]


def words(answer):
    return " ".join(b.get("text", "") for b in answer["blocks"])


def test_A07_matching_recall_with_scope_and_external_vin_check(service):
    answer = ask(service, f"Any recalls for my 2017 Hyundai Elantra? VIN {VIN}")
    found = {r["number"]: r for r in recalls(answer)}
    assert set(found) == ELANTRA
    recall = found["2017-055"]
    assert recall["component"] == "Brakes"
    assert recall["market"] == "CA"
    assert recall["applicability"] == "model and year only"
    assert recall["url"] == RECALL_PAGE + "2017055"
    assert recall["vinCheckUrl"] == vin_check("Hyundai")
    text = words(answer)
    assert "model and year only" in text
    assert "cannot tell whether your car is affected or already repaired" in text
    assert "others may exist" in text
    # The VIN reaches no other service, answer or trace.
    assert VIN not in json.dumps(answer) + service["trace"].read_text()
    assert VIN not in extract(f"2017 Elantra {VIN}", Facts()).model_dump_json()
    assert f'"tool": "{RECALL_TOOL}"' in service["trace"].read_text()


def test_seed_can_be_loaded_twice_without_duplicates():
    with closing(memory()) as db:
        before = [tuple(r) for r in db.execute("SELECT * FROM recall_vehicles")]
        for name in ("corpus", "recalls"):
            db.executescript((ROOT / f"data/{name}.sql").read_text())
        assert [tuple(r) for r in db.execute("SELECT * FROM recall_vehicles")] == before
        found = find_recalls(db, "Hyundai", "Elantra", 2017)
        assert {r["number"] for r in found} == ELANTRA


def test_brake_recall_question_does_not_blame_the_recall(service):
    answer = ask(service, "My 2017 Elantra brakes squeal, any brake recalls?")
    assert [r["number"] for r in recalls(answer)] == ["2017-055"]
    assert "does not show what is causing" in words(answer)
    # Recalls for other parts are counted, not hidden.
    assert "2 other recalls" in words(answer)


def test_one_question_when_the_year_is_missing(service):
    first = ask(service, "Any recalls for my Elantra?")
    assert first["status"] == "needs_input"
    assert "model year" in words(first)
    assert recalls(ask(service, "Any recalls for my Elantra?", "2017"))


def test_general_recall_question_never_hides_another_system(service):
    answer = ask(service, "2017 Elantra 2.0 L P0302, any recalls?")
    assert {r["number"] for r in recalls(answer)} == ELANTRA
    assert any(b["type"] == "source" for b in answer["blocks"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Recalls for a 2005 Elantra", "from model year 2008"),
        ("Recalls for a 2008 Tesla Model Y", "does not mean there are none"),
    ],
)
def test_no_match_is_never_an_all_clear(service, text, expected):
    answer = ask(service, text)
    assert answer["status"] == "partial"
    assert not recalls(answer)
    assert expected in words(answer)


def test_urgent_brake_message_still_comes_first(service):
    answer = ask(service, "2017 Elantra brake recall? The pedal goes to the floor")
    assert answer["urgency"] == "urgent"
    assert [b["type"] for b in answer["blocks"]] == ["text"]


def test_bulletin_survives_missing_recall_data(tmp_path):
    path = tmp_path / "evidence.sqlite"
    build(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM corpus_active")
    with stack(test=True, evidence_db=path) as config:
        both = ask(config, "2017 Elantra 2.0 L P0302, any recalls?")
        assert any(b["type"] == "source" for b in both["blocks"])
        assert "unavailable right now" in words(both)
        only = ask(config, "Any recalls for my 2017 Elantra?")
        assert only["status"] == "unavailable"


def test_unofficial_links_are_rejected():
    with closing(memory()) as db:
        found = next(
            r
            for r in find_recalls(db, "Hyundai", "Elantra", 2017)
            if r["number"] == "2017-055"
        )
    fields = {k: found[k] for k in ("id", "number", "issued", "system", "text", "url")}
    good = fields | {
        "component": found["sourceSystem"],
        "year": 2017,
        "make": "Hyundai",
        "model": "Elantra",
        "vinCheckUrl": vin_check("Hyundai"),
    }
    Recall.model_validate(good)
    for change in (
        {"url": "https://example.org/"},
        {"vinCheckUrl": "https://example.org/"},
        {"vinCheckUrl": None},
        {"make": "Ford"},
        {"number": "2017-056"},
    ):
        with pytest.raises(ValidationError):
            Recall.model_validate(good | change)


def test_seed_keeps_the_tables_in_step():
    with closing(sqlite3.connect(":memory:")) as db:
        seed(db)
        assert db.execute(
            "SELECT count(*) FROM recalls r LEFT JOIN recall_vehicles v USING(version,id) WHERE v.id IS NULL"
        ).fetchone() == (0,)


@pytest.mark.parametrize(
    ("text", "car", "number"),
    [
        ("Any recalls on a 2017 Elantra GT?", ("Hyundai", "Elantra GT"), "2023-125"),
        ("2022 F150 recalls", ("Ford", "F-150"), None),
        ("Any recalls on a 2022 Tesla Model Y?", ("Tesla", "Model Y"), None),
    ],
)
def test_other_makes_get_their_own_recalls_and_vin_check(service, text, car, number):
    answer = ask(service, text)
    if not recalls(answer):
        assert "does not mean there are none" in words(answer)
        return
    for r in recalls(answer):
        assert (r["make"], r["model"]) == car
        assert r.get("vinCheckUrl") == vin_check(car[0])
    if number:
        assert number in [r["number"] for r in recalls(answer)]


def test_every_listed_recall_can_be_shown():
    with closing(memory()) as db:
        cars = db.execute(
            "SELECT make,model,year,count(DISTINCT id) FROM recall_vehicles GROUP BY 1,2,3"
        ).fetchall()
    assert len({c[0] for c in cars}) > 50
    assert max(c[3] for c in cars) <= MOST_RECALLS


def test_a_shared_model_name_asks_for_the_make(service):
    first = ask(service, "Any recalls for my Grand Caravan?")
    assert first["status"] == "needs_input"
    assert "Chrysler or Dodge" in words(first)
    found = recalls(ask(service, "Any recalls for my Grand Caravan?", "Dodge, 2016"))
    assert found
    assert {r["make"] for r in found} == {"Dodge"}


def test_similar_listing_is_mentioned_and_can_be_chosen(service):
    first = ask(service, "Any recalls for my 2022 F-250?")
    assert "F-250 Super Duty" in words(first)
    found = recalls(
        ask(service, "Any recalls for my 2022 F-250?", "It's the F-250 Super Duty")
    )
    assert found
    assert {(r["model"], r["year"]) for r in found} == {("F-250 Super Duty", 2022)}


def test_unknown_car_is_asked_about_once_then_explained(service):
    text = "Any recalls for my 2019 Zorblax?"
    assert ask(service, text)["status"] == "needs_input"
    again = ask(service, text, "Zorblax")
    assert again["status"] == "partial"
    assert "did not check recalls" in words(again)


def test_the_car_with_most_recalls_is_shown_in_full(service):
    answer = ask(service, "Any recalls for my 2022 Ford Maverick?")
    with closing(memory()) as db:
        listed = find_recalls(db, "Ford", "Maverick", 2022)
    assert len(listed) >= 30
    assert {r["number"] for r in recalls(answer)} == {r["number"] for r in listed}


@pytest.mark.parametrize(
    "turns",
    [
        ("My 2017 Elantra brakes squeal",),
        ("My AC blows warm air", "2018 Honda Civic"),
        ("2012 Honda Civic",),
        ("2012 Honda Civic, any recalls?", "I have too much rust under the hood"),
        ("2012 Honda Civic, any recalls?", "my 2012 Civic is rusty"),
        ("hello",),
    ],
)
def test_recalls_are_never_mentioned_unless_asked(service, turns):
    answer = ask(service, *turns)
    assert not recalls(answer)
    assert "recall" not in json.dumps(answer).lower()


def test_a_recall_request_ends_once_it_is_answered():
    first = extract("2012 Civic, any recalls?", Facts())
    assert first.recalls
    assert not extract("I have rust under the hood", first).recalls
    # These still mean the same recalls, or another car's.
    for text in (
        "which one is serious?",
        "tell me about 2012-174",
        "and a 2015 Corolla?",
    ):
        assert extract(text, first).recalls, text
    assert extract("tell me about 2011-200", first).year == 2012
    # A car given later answers the open question.
    waiting = extract("any recalls?", Facts())
    assert extract("2012 Civic", waiting).recalls
