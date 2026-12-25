"""Private task handler and deterministic evidence rendering."""

import asyncio
import os
import re
import time

import httpx
from fastapi import FastAPI, HTTPException, Request
from mcp import ClientSession, McpError
from mcp.client.streamable_http import streamable_http_client
from pydantic import TypeAdapter, ValidationError

from services.a2a import CARD, DISCOVERY, Control, Send, Task
from services.common import (
    REVISION,
    TOOL,
    TTL,
    Query,
    Results,
    authorized,
    database,
    trace,
    uid,
)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
db = database("diagnosis")
calls = TypeAdapter(Send | Control)


def authenticate(request):
    if not authorized(request.headers, "DIAGNOSIS_KEY"):
        raise HTTPException(403)


@app.get(DISCOVERY)
async def card(request: Request):
    authenticate(request)
    trace("agent-card", "discovered")
    return CARD


async def lookup(facts):
    try:
        query = Query.model_validate(facts.model_dump())
    except ValidationError:
        return None
    url = os.environ["KNOWLEDGE_URL"] + "/mcp"
    headers = {"Authorization": "Bearer " + os.environ["KNOWLEDGE_KEY"]}
    async with (
        asyncio.timeout(4),
        httpx.AsyncClient(headers=headers, trust_env=False) as client,
        streamable_http_client(url, http_client=client) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        hello = await session.initialize()
        if hello.protocolVersion != REVISION:
            raise ValueError("Protocol revision mismatch")
        tools = (await session.list_tools()).tools
        if [t.name for t in tools] != [TOOL] or not tools[0].outputSchema:
            raise ValueError("Invalid catalogue")
        result = await session.call_tool(
            TOOL, {"vehicle": query.model_dump(exclude_none=True)}
        )
        if result.isError:
            raise ValueError("Search failed")
        items = Results.model_validate(result.structuredContent).bulletins
    if not items:
        return None
    item = items[0]
    if (
        query.code not in item.codes
        or query.year != item.vehicle["year"]
        or (query.engine and query.engine != item.vehicle["engine"])
        or (query.platform and query.platform not in item.vehicle["platforms"])
    ):
        raise ValueError("Conflicting evidence")
    return item


async def assess(msg):
    base = {"id": str(msg.taskId or uid()), "contextId": str(msg.contextId)}

    def notice(state, text):
        return {
            **base,
            "status": {
                "state": state,
                "message": {
                    "role": "ROLE_AGENT",
                    "messageId": uid(),
                    "parts": [{"text": text}],
                },
            },
        }

    facts = msg.parts[0].data.facts
    try:
        source = await lookup(facts)
    except (
        httpx.HTTPError,
        ValueError,
        TimeoutError,
        KeyError,
        ExceptionGroup,
        McpError,
    ):
        return notice(
            "TASK_STATE_FAILED",
            "Source unavailable. Try again later or ask a technician.",
        )
    if source and not facts.engine and not msg.taskId:
        return notice(
            "TASK_STATE_INPUT_REQUIRED", "What engine size does your Elantra have?"
        )
    finding = {
        "possibleCauses": [],
        "unknowns": [
            "Evidence gap. This demo has no matching bulletin for the vehicle details and code provided. The cause is unknown."
        ],
        "mechanicQuestion": "What checks could establish the cause of these symptoms?",
        "componentIds": [],
        "sources": [],
    }
    if source and facts.engine:
        finding = {
            "possibleCauses": [
                {
                    "description": f"For {facts.code} on certain US 2017 Elantra AD/ADA 2.0 L vehicles, this bulletin may apply. {source.summary}",
                    "sourceIds": [source.id],
                }
            ],
            "unknowns": [
                "Canadian applicability unverified. This does not confirm a failed component or establish roadworthiness."
            ],
            "mechanicQuestion": "Does this bulletin or a later revision apply to my vehicle, and what does inspection show before replacing parts?",
            "componentIds": ["coil"],
            "sources": [source.model_dump()],
        }
    return {
        **base,
        "status": {"state": "TASK_STATE_COMPLETED"},
        "artifacts": [{"artifactId": uid(), "parts": [{"data": finding}]}],
    }


@app.post("/a2a")
async def handle(request: Request):
    authenticate(request)
    owner = request.headers.get("x-owner", "")
    if not re.fullmatch("[a-f0-9]{64}", owner):
        raise HTTPException(403)
    try:
        raw = await request.json()
    except ValueError:
        raw = None
    rpc = {"jsonrpc": "2.0", "id": raw.get("id") if isinstance(raw, dict) else None}

    def error(code, message):
        return {**rpc, "error": {"code": code, "message": message}}

    if request.headers.get("a2a-version") != "1.0":
        return error(-32009, "Unsupported version")
    try:
        call = calls.validate_python(raw)
    except ValidationError:
        return error(-32602, "Invalid parameters")
    msg = call.params.message if isinstance(call, Send) else None
    ref = msg.taskId if msg else call.params.id

    def result(t):
        trace(call.method, t["status"]["state"], resumed=bool(msg and ref))
        return {**rpc, "result": {"task": t} if msg else t}

    with db:
        db.execute("DELETE FROM tasks WHERE expires<=?", (time.time(),))

    def cached():
        if msg:
            return db.execute(
                "SELECT payload FROM messages WHERE owner=? AND message=?",
                (owner, str(msg.messageId)),
            ).fetchone()

    if saved := cached():
        return result(Task.validate_json(saved["payload"]).model_dump(mode="json"))
    row = (
        db.execute(
            "SELECT * FROM tasks WHERE owner=? AND id=?", (owner, str(ref))
        ).fetchone()
        if ref
        else None
    )
    if ref and (not row or (msg and row["context"] != str(msg.contextId))):
        return error(-32001, "Task not found")
    if call.method == "GetTask":
        return result(Task.validate_json(row["payload"]).model_dump(mode="json"))
    if row and row["state"] != "TASK_STATE_INPUT_REQUIRED":
        return error(-32002 if not msg else -32602, "Task is terminal")
    task = (
        await assess(msg)
        if msg
        else {
            "id": str(ref),
            "contextId": row["context"],
            "status": {"state": "TASK_STATE_CANCELED"},
        }
    )
    typed = Task.validate_python(task)
    payload = typed.model_dump_json()
    if saved := cached():
        return result(Task.validate_json(saved["payload"]).model_dump(mode="json"))
    with db:
        expiry = time.time() + TTL
        state = task["status"]["state"]
        if row:
            changed = db.execute(
                "UPDATE tasks SET state=?,version=version+1,payload=?,expires=? WHERE owner=? AND id=? AND version=?",
                (state, payload, expiry, owner, str(ref), row["version"]),
            )
            if not changed.rowcount:
                return error(-32602, "Task changed")
        else:
            db.execute(
                "INSERT INTO tasks VALUES(?,?,?,1,?,?,?)",
                (owner, task["id"], task["contextId"], state, payload, expiry),
            )
        if msg:
            db.execute(
                "INSERT INTO messages VALUES(?,?,?,?)",
                (owner, str(msg.messageId), task["id"], payload),
            )
    return result(task)
