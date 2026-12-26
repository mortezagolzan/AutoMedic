"""The Visualization agent, its scene registry and what happens when it is missing."""

from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from services import a2a
from services.common import NOTES, REVISION, ROOT, SCENE_TOOL, SCENES, Answer, Scene
from services.launch import stack
from services.policy import part, urgent
from services.writer import RULES, parse
from tests.test_recalls import ask, words


@pytest.fixture(scope="module")
def service():
    with stack(test=True) as config:
        yield config


def scenes(answer):
    return [b["scene"] for b in answer["blocks"] if b["type"] == "scene"]


def test_A12_shows_the_caliper(service):
    answer = ask(service, "Where is the caliper?")
    (scene,) = scenes(answer)
    assert (scene["assembly"], scene["focus"]) == ("brakes", "caliper")
    assert scene["illustrative"] is True
    assert "caliper stays in place" in words(answer)
    assert "What problem" not in words(answer)


def test_A13_shows_the_spark_plug(service):
    answer = ask(service, "Show me where the spark plug is.")
    assert "note" not in [b["type"] for b in answer["blocks"]]
    (scene,) = scenes(answer)
    assert scene["assembly"] == "ignition"
    assert scene["focus"] == "spark_plug"
    assert not any("url" in name.lower() for name in scene)


def test_the_answer_survives_without_the_viewer():
    with stack(test=True, without_viewer=True) as config:
        answer = ask(config, "2017 Hyundai Elantra 2.0 L P0302")
        assert answer["status"] == "completed"
        assert any(b["type"] == "source" for b in answer["blocks"])
        assert not scenes(answer)
        assert {s["name"]: s["result"] for s in answer["steps"]}[
            "Visualization agent (A2A)"
        ] == "Unavailable"
        assert "caliper" in words(ask(config, "Where is the caliper?"))


def test_activity_names_each_stage_and_repeats_nothing_private(service):
    answer = ask(service, "I am Sam, 2017 Hyundai Elantra 2.0 L P0302")
    assert [s["name"] for s in answer["steps"]] == [
        "Diagnosis agent (A2A)",
        "Knowledge search (MCP)",
        "Safety check",
        "Visualization agent (A2A)",
        "Scene registry (MCP)",
    ]
    assert "Sam" not in str(answer["steps"])
    urgent = ask(service, "my brake pedal goes to the floor, where is the caliper?")
    assert urgent["steps"][-1]["result"] == "Urgent (backup word list)"
    assert not scenes(urgent)


def test_private_agent_and_registry_need_their_own_keys(service):
    url = service["visualization"]
    message = a2a.show_message(uuid4(), uuid4(), "pads", ["rotor", "coil", "pads"])
    body = message.model_dump(mode="json", exclude_none=True)
    headers = {"A2A-Version": "1.0", "x-owner": "a" * 64}
    with httpx.Client(base_url=url, trust_env=False) as client:
        for key in ("dkey", "kkey", "skey"):
            bad = headers | {"Authorization": "Bearer " + service[key]}
            assert client.post("/a2a", json=body, headers=bad).status_code == 403
        good = headers | {"Authorization": "Bearer " + service["vkey"]}
        first = client.post("/a2a", json=body, headers=good).json()["result"]["task"]
        scene = first["artifacts"][0]["parts"][0]["data"]["scene"]
        # A part of the other assembly, or the main part again, is not highlighted.
        assert (scene["focus"], scene["highlight"]) == ("pads", ["rotor"])
        again = client.post("/a2a", json=body, headers=good).json()["result"]["task"]
        assert again["id"] == first["id"]
        body["params"]["message"]["parts"][0]["data"]["component"] = "https://x.test"
        wrong = client.post("/a2a", json=body, headers=good).json()
        assert wrong["error"]["code"] == -32602
        call = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": SCENE_TOOL, "arguments": {"component": "engine_block"}},
        }
        registry = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": REVISION,
        }
        denied = registry | {"Authorization": "Bearer " + service["vkey"]}
        assert client.post("/mcp", json=call, headers=denied).status_code == 403
        allowed = registry | {"Authorization": "Bearer " + service["skey"]}
        result = client.post("/mcp", json=call, headers=allowed).json()["result"]
        assert result["isError"] is True


def test_only_reviewed_views_are_accepted():
    good = SCENES["caliper"]
    assert Scene(**good, highlight=["pads"]).illustrative
    for change in (
        {"text": "This is your car."},
        {"action": "spin_everything"},
        {"assembly": "ignition"},
        {"highlight": ["coil"]},
        {"url": "https://example.org/model.glb"},
    ):
        with pytest.raises(ValidationError):
            Scene(**(good | change))
    assert Answer.model_fields["steps"].default == []


def test_the_model_can_only_name_parts_in_the_library():
    def show(line):
        return parse(f"DANGER: no\nHi.\nQUESTION: none\nRECALLS: none\n{line}").show

    assert show("SHOW: pads, rotor") == ["pads", "rotor"]
    assert show("SHOW: Spark plug, coil.") == ["spark_plug", "coil"]
    assert show("SHOW: Serpentine belt, battery") == ["serpentine_belt", "battery"]
    assert show("SHOW: none") == show("") == []
    assert show("SHOW: turbocharger, https://x.test/a.glb") == []


def test_the_backup_answer_shows_the_problem_once(service):
    (scene,) = scenes(ask(service, "My car is overheating"))
    assert (scene["focus"], scene["highlight"]) == (
        "radiator",
        ["thermostat", "water_pump"],
    )
    assert not scenes(ask(service, "My car is overheating", "since last week"))
    for note in NOTES.values():
        kinds = {SCENES[p]["assembly"] for p in note.get("show", [])}
        assert len(kinds) <= 1


def test_the_backup_shows_a_part_named_anywhere(service):
    text = (
        "my mechanic says i have a problem in my muffler! can you show me what it is?"
    )
    answer = ask(service, text)
    (scene,) = scenes(answer)
    assert (scene["assembly"], scene["focus"]) == ("exhaust", "muffler")
    assert "quiets the engine" in words(answer)
    assert not scenes(ask(service, "hello there"))


def test_every_part_has_a_model_and_the_ai_knows_it():
    folders = {p.name for p in (ROOT / "visualization/assemblies").iterdir()}
    for name, view in SCENES.items():
        assert Scene(**view).focus == name
        assert view["assembly"] in folders
        code = ROOT / "visualization/assemblies" / view["assembly"] / "index.js"
        assert f"{name}: {{" in code.read_text()
        assert name in RULES
        # The backup understands a plain question about each part too.
        assert part(f"what is the {name.replace('_', ' ')}?") == name


def test_words_that_only_mention_a_part_do_not_open_a_view():
    assert part("my brake pads squeal") is None
    assert part("what is wrong with my battery") is None
    assert part("what is a rotor?") == "rotor"
    assert part("where are the brake pads") == "pads"


def test_braking_softly_is_not_a_soft_pedal():
    assert not urgent("grinding noise when I brake softly")
    assert not urgent("it squeals when I press the brake all the way down")
    assert not urgent("I cant break the bolt loose")
    assert urgent("the brake pedal is soft")
    assert urgent("my brakes feel softer than before")
