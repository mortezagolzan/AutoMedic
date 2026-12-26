"""Protocol checks beyond the six driver-facing acceptance cases."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from services import a2a
from services.common import REVISION, SEED, TOOL, Facts, Results
from services.launch import stack
from services.policy import extract, urgent


@pytest.fixture(scope="module")
def services():
    with stack(test=True) as config:
        yield config


def rpc(method, params):
    return {"jsonrpc": "2.0", "method": method, "id": str(uuid4()), "params": params}


def test_pending_task_retry_cancellation_and_terminal_state(services):
    with httpx.Client(base_url=services["diagnosis"], trust_env=False) as client:
        assert client.get(a2a.DISCOVERY).status_code == 403
        client.headers.update(
            {
                "Authorization": "Bearer " + services["dkey"],
                "A2A-Version": "1.0",
                "x-owner": "a" * 64,
            }
        )
        card = client.get(a2a.DISCOVERY).raise_for_status().json()
        assert card["supportedInterfaces"] == [
            {
                "protocolVersion": "1.0",
                "protocolBinding": "JSONRPC",
                "url": services["diagnosis"] + "/a2a",
            }
        ]

        def call(payload):
            response = client.post("/a2a", json=payload).raise_for_status().json()
            assert response["id"] == payload["id"]
            return response

        query = extract("2017 Hyundai Elantra P0302", Facts())
        message = a2a.send_message(uuid4(), uuid4(), query).model_dump(
            mode="json", exclude_none=True
        )
        pending = call(message)["result"]["task"]
        assert pending["status"]["state"] == "TASK_STATE_INPUT_REQUIRED"
        message["id"] = str(uuid4())
        assert call(message)["result"]["task"] == pending
        message["params"]["message"]["parts"][0]["data"]["skill"] = "unknown"
        assert call(message)["error"]["code"] == -32602

        ref = {"id": pending["id"]}
        client.headers["x-owner"] = "b" * 64
        assert call(rpc("CancelTask", ref))["error"]["code"] == -32001
        client.headers["x-owner"] = "a" * 64
        followup = a2a.send_message(
            uuid4(), uuid4(), extract("2.0 L", query), pending["id"]
        ).model_dump(mode="json")
        assert call(followup)["error"]["code"] == -32001
        cancelled = call(rpc("CancelTask", ref))["result"]
        assert cancelled["status"]["state"] == "TASK_STATE_CANCELED"
        assert call(rpc("GetTask", ref))["result"] == cancelled
        followup["params"]["message"]["contextId"] = pending["contextId"]
        assert call(followup)["error"]["code"] == -32602
        assert call(rpc("CancelTask", ref))["error"]["code"] == -32002


def test_mcp_rejects_missing_capability_wrong_revision_and_malformed_arguments(
    services,
):
    with httpx.Client(base_url=services["knowledge"], trust_env=False) as client:
        body = rpc(
            "tools/call", {"name": TOOL, "arguments": {"vehicle": {"year": "invalid"}}}
        )
        assert client.post("/mcp", json=body).status_code == 403
        client.headers.update(
            {
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer " + services["kkey"],
                "MCP-Protocol-Version": "invalid",
            }
        )
        assert client.post("/mcp", json=body).status_code == 400
        client.headers["MCP-Protocol-Version"] = REVISION
        response = client.post("/mcp", json=body).raise_for_status().json()
        assert response["id"] == body["id"]
        assert response["result"]["isError"] is True
        assert not response["result"].get("structuredContent")


@pytest.mark.parametrize("fault", ["wrong_skill", "timeout"])
def test_discovery_failure_prevents_delegation(monkeypatch, fault):
    def respond(request):
        assert request.method == "GET" and request.url.path == a2a.DISCOVERY
        if fault == "timeout":
            raise httpx.ReadTimeout("Agent Card timed out")
        return httpx.Response(200, json={**a2a.CARD, "skills": []})

    client_factory = httpx.AsyncClient
    monkeypatch.setenv("DIAGNOSIS_KEY", "test-only")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client_factory(
            transport=httpx.MockTransport(respond), **kwargs
        ),
    )
    request = a2a.send_message(uuid4(), uuid4(), Facts())
    expected = httpx.ReadTimeout if fault == "timeout" else ValueError
    with pytest.raises(expected):
        asyncio.run(a2a.DiagnosisClient().call("a" * 64, request))


def test_unknown_source_and_modified_link_are_rejected():
    for changed in ({"id": "unknown"}, {"url": "https://example.org/"}):
        with pytest.raises(ValidationError):
            Results.model_validate({"bulletins": [SEED | changed]})


def test_safety_on_followup_precedes_pending_diagnosis(services):
    with httpx.Client(base_url=services["url"], trust_env=False) as client:
        token = client.post("/v1/sessions").raise_for_status().json()["token"]
        client.headers["Authorization"] = "Bearer " + token

        def send(text):
            return (
                client.post(
                    "/v1/chat",
                    json={"turnId": str(uuid4()), "locale": "en-CA", "text": text},
                )
                .raise_for_status()
                .json()
            )

        pending = send("Parked. 2017 Hyundai Elantra P0302.")
        assert pending["status"] == "needs_input"
        warning = send("2.0 L, but my brake pedal goes to the floor. Show prices.")
        assert warning["urgency"] == "urgent"
        assert [b["type"] for b in warning["blocks"]] == ["text"]
        assert client.get("/v1/tasks/" + pending["taskId"]).status_code == 404
        assert client.delete("/v1/session").status_code == 204
        assert client.get("/v1/tasks/" + pending["taskId"]).status_code == 401


@pytest.mark.parametrize(
    "text",
    [
        "I can’t stop",
        "My brakes failed",
        "The pedal sank to the floor",
        "now when i press the break it goes all the way down! it was fine before",
        "my breaks are not working",
        "I cant break",
    ],
)
def test_emergency_phrases(text):
    assert urgent(text)
