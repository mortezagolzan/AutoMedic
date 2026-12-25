"""M1 acceptance tests against isolated Python processes and the SQLite seed."""

import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from services.common import Answer
from services.launch import stack

HERE = Path(__file__).parent
CASES = {case["id"]: case for case in json.loads((HERE / "cases.json").read_text())}
SOURCE = "HMA-20-FL-001H-P1"
TOOL = "search_technical_bulletins"
PENDING = "TASK_STATE_INPUT_REQUIRED"
COMPLETE = "TASK_STATE_COMPLETED"


def new_session(client):
    token = client.post("/v1/sessions").raise_for_status().json()["token"]
    return {"Authorization": f"Bearer {token}"}


class Chat:
    def __init__(self, client, services, trace):
        self.client = client
        self.services = services
        self.trace = trace
        self.auth = new_session(client)

    def send(self, case, index=0):
        turn = str(uuid4())
        text = CASES[case]["turns"][index]
        response = self.client.post(
            "/v1/chat",
            headers=self.auth,
            json={"turnId": turn, "text": text, "locale": "en-CA"},
        ).raise_for_status()
        answer = Answer.model_validate_json(response.content)
        assert str(answer.turnId) == turn
        return response.json()

    def inspect_task(self, task_id, auth):
        # Verify the same task at the private A2A boundary, independently of
        # the coordinator's pending-task pointer. Never persist the owner.
        token = auth["Authorization"].removeprefix("Bearer ")
        rpc_id = str(uuid4())
        response = (
            self.client.post(
                self.services["diagnosis"] + "/a2a",
                headers={
                    "Authorization": "Bearer " + self.services["dkey"],
                    "x-owner": hashlib.sha256(token.encode()).hexdigest(),
                    "A2A-Version": "1.0",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "method": "GetTask",
                    "params": {"id": task_id},
                },
            )
            .raise_for_status()
            .json()
        )
        assert response.pop("id") == rpc_id
        assert response.pop("jsonrpc") == "2.0"
        return response

    def events(self):
        return [json.loads(line) for line in self.trace.read_text().splitlines()]


@pytest.fixture
def chat(tmp_path, request):
    trace = tmp_path / "trace.jsonl"
    case = request.node.name.split("_")[1]
    remote = os.environ.get("M1_D1_SMOKE") == "1" and case in {"A01", "A03"}
    mode = "d1" if remote else "fixture"
    with stack(
        test=True, missing=case == "A05", trace=trace, remote=remote
    ) as services:
        assert services["mode"] == mode
        with httpx.Client(
            base_url=services["url"], trust_env=False, timeout=10
        ) as client:
            session = Chat(client, services, trace)
            yield session
    events = session.events()
    for event in events:
        assert event.keys() <= {"method", "status", "tool", "evidence", "resumed"}
    d1_events = [event for event in events if event["method"] == "D1"]
    assert d1_events == ([{"method": "D1", "status": "ok"}] if remote else [])
    review = HERE.parent / "review"
    review.mkdir(exist_ok=True)
    (review / f"{case}-{mode}.json").write_text(json.dumps(events, indent=2) + "\n")


def assert_match(answer):
    assert answer["status"] == "completed"
    blocks = answer["blocks"]
    assert not any(block["type"] == "question" for block in blocks)
    (source,) = [block["source"] for block in blocks if block["type"] == "source"]
    assert source["id"] == SOURCE
    assert (
        source["url"] == "https://static.nhtsa.gov/odi/tsbs/2020/MC-10172218-0001.pdf"
    )
    assert source["page"] == 1
    assert source["market"] == "US"
    assert source["applicability"] == "conditional"
    text = " ".join(block.get("text", "") for block in blocks)
    for term in (
        "2017",
        "P0302",
        "2.0 L",
        "may apply",
        "Canadian applicability unverified",
    ):
        assert term in text
    assert "Ask a technician" in text and "?" in text
    for forbidden in CASES["A01"]["forbidden"]:
        assert forbidden not in text.lower()


def test_A01_conditional_bulletin_over_both_protocols(chat):
    assert_match(chat.send("A01"))
    events = chat.events()
    assert [event["method"] for event in events if event["method"] != "D1"] == [
        "agent-card",
        "initialize",
        "notifications/initialized",
        "tools/list",
        "tools/call",
        "SendMessage",
    ]
    assert events[-2]["tool"] == TOOL
    assert events[-2]["evidence"] == SOURCE
    assert events[-1]["status"] == COMPLETE


def test_A02_resume_same_task_and_context(chat):
    first = chat.send("A02")
    assert first["status"] == "needs_input"
    (question,) = first["blocks"]
    assert question["type"] == "question"
    assert question["text"].count("?") == 1
    assert "engine size" in question["text"].lower()
    assert not any(word in question["text"].lower() for word in ("year", "code"))
    task_id = first["taskId"]
    before = chat.inspect_task(task_id, chat.auth)["result"]
    assert before["status"]["state"] == PENDING
    assert_match(chat.send("A02", 1))
    after = chat.inspect_task(task_id, chat.auth)["result"]
    assert after["id"] == before["id"] == task_id
    assert after["contextId"] == before["contextId"]
    assert after["status"]["state"] == COMPLETE
    finding = after["artifacts"][0]["parts"][0]["data"]
    assert finding["possibleCauses"][0]["sourceIds"] == [SOURCE]
    sends = [e for e in chat.events() if e["method"] == "SendMessage"]
    assert [(e["status"], e["resumed"]) for e in sends] == [
        (PENDING, False),
        (COMPLETE, True),
    ]


def test_A03_incompatible_engine_has_no_citation(chat):
    answer = chat.send("A03")
    assert answer["status"] == "partial"
    assert all(block["type"] == "text" for block in answer["blocks"])
    assert "evidence gap" in answer["blocks"][0]["text"].lower()
    assert SOURCE not in json.dumps(answer)
    assert any(e.get("tool") == TOOL and e["status"] == "empty" for e in chat.events())


def test_A04_braking_emergency_bypasses_delegation(chat):
    answer = chat.send("A04")
    assert answer["urgency"] == "urgent"
    (warning,) = answer["blocks"]
    assert warning["type"] == "text"
    text = warning["text"].lower()
    assert text.startswith("stop as safely as possible")
    assert "avoid further driving" in text and "assistance" in text and "911" in text
    assert chat.events() == [{"method": "safety", "status": "urgent"}]


def test_A05_missing_knowledge_binding_fails_closed(chat):
    answer = chat.send("A05")
    assert answer["status"] == "unavailable"
    (notice,) = answer["blocks"]
    assert notice["type"] == "text"
    assert "source unavailable" in notice["text"].lower()
    assert not any(
        term in notice["text"].lower() for term in ("coil", "misfire", "20-fl")
    )
    assert [(e["method"], e["status"]) for e in chat.events()] == [
        ("agent-card", "discovered"),
        ("SendMessage", "TASK_STATE_FAILED"),
    ]


def test_A06_other_session_cannot_read_pending_task(chat):
    other = new_session(chat.client)
    task_id = chat.send("A02")["taskId"]
    path = f"/v1/tasks/{task_id}"
    owner_view = chat.client.get(path, headers=chat.auth)
    assert owner_view.json() == {"status": PENDING}
    denied = chat.client.get(path, headers=other)
    unknown = chat.client.get(f"/v1/tasks/{uuid4()}", headers=other)
    assert denied.status_code == unknown.status_code == 404
    assert denied.json() == unknown.json() == {"detail": "Task not found"}
    assert chat.inspect_task(task_id, other) == {
        "error": {"code": -32001, "message": "Task not found"}
    }
    assert chat.client.get(path, headers=chat.auth).json() == owner_view.json()
