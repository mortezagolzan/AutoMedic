"""General notes help with everyday problems without claiming to explain this car."""

import re

import pytest

from services.common import NOTES, Facts, Note
from services.policy import extract, problem, urgent
from tests.test_recalls import ask, recalls, service, words  # noqa: F401


def notes(answer):
    return [b["note"] for b in answer["blocks"] if b["type"] == "note"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("My AC blows warm air", "ac"),
        ("the air conditioning stopped", "ac"),
        ("no heat in my car", "no-heat"),
        ("it won’t start in the cold", "no-start"),
        ("my car is overheating", "overheating"),
        ("the oil light came on", "oil"),
        ("I smell gas in the cabin", "fuel-smell"),
        ("the steering wheel shakes on the highway", "steering"),
        ("clunk when I hit a bump", "suspension"),
        ("the transmission is slipping", "transmission"),
        ("tire pressure warning", "tires"),
        ("humming at 80", "wheel-noise"),
        ("squeal from the engine when cold", "belt"),
        ("check engine light is on", "check-engine"),
        ("my brakes squeal", "brake-noise"),
        ("the steering wheel shakes when I brake", "brake-noise"),
        ("engine shakes at idle", "misfire"),
        ("the entire car is red", None),
        ("any recalls for my 2018 Civic?", None),
        ("hello", None),
    ],
)
def test_problem_is_recognized(text, expected):
    assert problem(text) == expected


def test_every_note_is_complete_and_makes_no_diagnosis():
    for name, note in NOTES.items():
        Note(title=note["title"], causes=note["causes"], stop=note["stop"])
        assert note["ask"].endswith("?")
        words = " ".join([note["title"], note["stop"], *note["causes"]]).lower()
        assert not re.search(r"your .* is (?:broken|failed)|definitely|diagnos", words)
        assert Facts(topic=name)


def test_note_without_a_car(service):  # noqa: F811
    answer = ask(service, "My AC blows warm air")
    (note,) = notes(answer)
    assert note["title"] == "Air conditioning not cooling"
    assert "make, model and year" in words(answer)
    assert "Evidence gap" not in words(answer)


def test_note_counts_recalls_and_the_driver_can_open_them(service):  # noqa: F811
    first = ask(service, "My AC blows warm air", "2018 Honda Civic")
    assert notes(first)
    assert not recalls(first)
    assert "for the 2018 Honda Civic" in words(first)
    assert "any recalls?" in words(first)
    opened = ask(service, "My AC blows warm air", "2018 Honda Civic", "any recalls?")
    assert recalls(opened)
    assert not notes(opened)


def test_brake_noise_gets_a_note_and_brake_recalls(service):  # noqa: F811
    answer = ask(service, "My 2017 Elantra brakes squeal")
    assert notes(answer)[0]["title"] == "Brake noise or shaking"
    assert [r["system"] for r in recalls(answer)] == ["brakes"]


def test_unknown_problem_says_what_to_add(service):  # noqa: F811
    answer = ask(service, "hello there")
    assert not notes(answer)
    assert "did not recognize the problem" in words(answer)


def test_danger_still_wins(service):  # noqa: F811
    assert urgent("AC is off and the brake pedal sinks")
    answer = ask(service, "AC is off and the brake pedal sinks")
    assert answer["urgency"] == "urgent"
    assert not notes(answer)


def test_new_topic_replaces_the_old_one():
    first = extract("2018 Civic any recalls?", Facts())
    second = extract("my AC blows warm", first)
    assert (second.topic, second.recalls, second.model) == ("ac", False, "Civic")
    assert extract("any recalls?", second).topic is None
