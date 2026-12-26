"""Public API. Sessions live in SQLite or behind the D1 binding."""

import asyncio
import hashlib
import json
import os
import re
import secrets
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import TypedDict
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from services.a2a import CompleteTask, Control, DiagnosisClient, send_message
from services.common import (
    HISTORY,
    TTL,
    Answer,
    Facts,
    Line,
    NoteBlock,
    RecallBlock,
    Source,
    Text,
    Turn,
    database,
    progress,
    trace,
    uid,
)
from services.policy import EMERGENCY, extract, urgent
from services.store import Store, StoreError
from services.writer import private

db = database("coordinator")
store = Store("coordinator", db)
agent = DiagnosisClient()


def cleanup():
    with db:
        db.execute("DELETE FROM m1_sessions WHERE expires<=?", (time.time(),))
        db.execute("DELETE FROM budget_counters WHERE expires<=?", (time.time(),))


@asynccontextmanager
async def lifespan(app):
    async def sweep():
        while True:
            await asyncio.sleep(60)
            cleanup()

    job = asyncio.create_task(sweep())
    try:
        yield
    finally:
        job.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
origins = [os.getenv("PUBLIC_ORIGIN", "http://127.0.0.1:4173")]
if os.getenv("SERVE_WEB"):
    from fastapi.responses import RedirectResponse
    from fastapi.staticfiles import StaticFiles

    origins.append("https://mortezagolzan.github.io")
    app.mount("/AutoMedic", StaticFiles(directory="/app/web", html=True))

    @app.get("/")
    async def home():
        return RedirectResponse("/AutoMedic/")


@app.exception_handler(StoreError)
async def unavailable(request, exc):
    return JSONResponse({"detail": "Storage unavailable"}, status_code=503)


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


class State(TypedDict, total=False):
    turn: Turn
    owner: str
    context: str
    pending: str | None
    facts: Facts
    history: list[Line]
    emit: Callable | None
    answer: Answer


def remember(facts, history, turn, answer):
    """Facts and the last few lines, kept only until the session ends or is reset."""
    said = "\n".join(b.text for b in answer.blocks if isinstance(b, Text))
    lines = [*history, Line(driver=True, text=private(turn.text))]
    if said:
        lines.append(Line(driver=False, text=private(said)[:700]))
    return json.dumps(
        facts.model_dump(exclude_none=True)
        | {"history": [h.model_dump() for h in lines[-HISTORY:]]}
    )


def recall_memory(saved):
    data = json.loads(saved)
    return [Line.model_validate(h) for h in data.pop("history", [])], (
        Facts.model_validate(data)
    )


def safety(state: State):
    turn = state["turn"]
    if urgent(turn.text):
        trace("safety", "urgent")
        return {
            "facts": Facts(),
            "answer": Answer(
                turnId=turn.turnId,
                status="completed",
                urgency="urgent",
                blocks=[Text(text=EMERGENCY)],
            ),
        }

    return {"facts": extract(turn.text, state["facts"])}


def conversation(turn, f):
    """The model's words, then cards that come only from our own data."""
    w = f.written
    if w.danger:
        # In an emergency, show only the reviewed warning.
        return Answer(
            turnId=turn.turnId,
            status="completed",
            urgency="urgent",
            blocks=[Text(text=EMERGENCY)],
        )
    blocks = []
    lines = (line.strip() for line in w.reply.replace("*", "").splitlines())
    blocks.extend(Text(text=line) for line in lines if line)
    blocks.extend(RecallBlock(recall=r) for r in f.recalls)
    blocks.extend(Source(source=s) for s in f.sources)
    blocks.extend(Text(text=t) for t in f.notes)
    if w.question:
        blocks.append(Text(type="question", text=w.question))
    return Answer(
        turnId=turn.turnId,
        status="completed",
        model=w.model,
        blocks=blocks,
    )


async def diagnose(state: State):
    turn = state["turn"]
    rpc = send_message(
        turn.turnId,
        state["context"],
        state["facts"],
        state["pending"],
        private(turn.text)[:1000],
        state["history"],
        stream=bool(state.get("emit")),
    )
    try:
        task = await agent.call(state["owner"], rpc, state.get("emit"))
        if isinstance(task, CompleteTask):
            f = task.artifacts[0].parts[0].data
            if f.written:
                return {"answer": conversation(turn, f)}
            # Say first that a code has no matching evidence.
            gaps = [t for t in f.unknowns if t.startswith("Evidence gap")]
            blocks = [Text(text=t) for t in gaps]
            if f.guidance:
                blocks.append(NoteBlock(note=f.guidance))
            blocks.extend(Text(text=t) for t in f.notes)
            blocks.extend(RecallBlock(recall=r) for r in f.recalls)
            blocks.extend(Text(text=c.description) for c in f.possibleCauses)
            blocks.extend(Text(text=t) for t in f.unknowns if t not in gaps)
            if f.mechanicQuestion:
                blocks.append(Text(text="Ask a technician · " + f.mechanicQuestion))
            blocks.extend(Source(source=s) for s in f.sources)
            return {
                "answer": Answer(
                    turnId=turn.turnId,
                    status="completed" if f.sources or f.recalls else "partial",
                    blocks=blocks,
                )
            }
        if task.status.state == "TASK_STATE_INPUT_REQUIRED":
            return {
                "answer": Answer(
                    turnId=turn.turnId,
                    status="needs_input",
                    taskId=task.id,
                    blocks=[
                        Text(type="question", text=task.status.message.parts[0].text)
                    ],
                )
            }
    except (httpx.HTTPError, ValueError, TypeError, TimeoutError, KeyError):
        trace("diagnosis", "unavailable")
    return {
        "answer": Answer(
            turnId=turn.turnId,
            status="unavailable",
            blocks=[
                Text(
                    text="Source unavailable. Please try again later or ask a technician."
                )
            ],
        )
    }


graph = StateGraph(State)
graph.add_node("safety", safety)
graph.add_node("diagnosis", diagnose)
graph.add_edge(START, "safety")
graph.add_conditional_edges(
    "safety", lambda s: END if "answer" in s else "diagnosis", [END, "diagnosis"]
)
graph.add_edge("diagnosis", END)
workflow = graph.compile()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def budget(key, maximum):
    minute = int(time.time()) // 60
    with db:
        changed = db.execute(
            "INSERT INTO budget_counters VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET used=used+1 WHERE used<?",
            (f"{key}:{minute}", (minute + 1) * 60, maximum),
        )
    if not changed.rowcount:
        raise HTTPException(429, "Retry next minute")


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.headers.get("origin") and request.headers["origin"] not in origins:
        return Response(status_code=403)
    if request.url.path == "/health" or request.url.path.startswith("/AutoMedic/"):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response
    cleanup()
    try:
        budget("global", 120)
    except HTTPException:
        return Response(status_code=429)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
async def health():
    return {"status": "ready"}


@app.post("/v1/sessions", status_code=201)
async def start():
    budget("new", 30)
    token = secrets.token_urlsafe(32)
    await store.run("start", digest(token), uid(), int(time.time()) + TTL)
    return {"token": token}


async def session(request, turn_id=""):
    header = request.headers.get("authorization", "")
    if not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", header):
        raise HTTPException(401, "Session expired")
    owner = digest(header.removeprefix("Bearer "))
    row = await store.run("session", turn_id, owner)
    if not row:
        raise HTTPException(401, "Session expired")
    return row


@app.delete("/v1/session", status_code=204)
async def reset(request: Request):
    row = await session(request)
    await store.run("reset", row["owner"])


@app.get("/v1/tasks/{task_id}")
async def get_task(task_id: UUID, request: Request):
    row = await session(request)
    budget(row["owner"], 12)
    if row["pending"] != str(task_id):
        raise HTTPException(404, "Task not found")
    rpc = Control.model_validate(
        {"id": uid(), "method": "GetTask", "jsonrpc": "2.0", "params": {"id": task_id}}
    )
    try:
        result = await agent.call(row["owner"], rpc)
    except (httpx.HTTPError, ValueError, TypeError, TimeoutError, KeyError):
        raise HTTPException(503, "Task unavailable") from None
    return {"status": result.status.state}


@app.post("/v1/chat")
async def chat(request: Request):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 8192:
            raise HTTPException(413)
        body.extend(chunk)
    try:
        turn = Turn.model_validate_json(body)
    except ValidationError:
        raise HTTPException(400, "Invalid message") from None
    if not turn.text.strip():
        raise HTTPException(400, "Empty message")
    key = str(turn.turnId)
    row = await session(request, key)
    owner = row["owner"]
    budget(owner, 12)
    fingerprint = digest(owner + turn.model_dump_json())
    if row["response"]:
        if fingerprint != row["digest"]:
            raise HTTPException(409, "Turn already used")
        return JSONResponse(
            Answer.model_validate_json(row["response"]).model_dump(
                mode="json", exclude_none=True
            )
        )
    revision = row["revision"]
    if not await store.run("claim", key, owner, revision):
        if urgent(turn.text):
            return Answer(
                turnId=turn.turnId,
                status="completed",
                urgency="urgent",
                blocks=[Text(text=EMERGENCY)],
            ).model_dump(exclude_none=True)
        raise HTTPException(409, "Turn in progress")

    async def run(emit=None):
        try:
            history, facts = recall_memory(row["facts"])
            result = await workflow.ainvoke(
                {
                    "turn": turn,
                    "owner": owner,
                    "context": row["context"],
                    "pending": row["pending"],
                    "facts": facts,
                    "history": history,
                    "emit": emit,
                }
            )
            answer = result["answer"]
            changed = await store.run(
                "finish",
                remember(result["facts"], history, turn, answer),
                str(answer.taskId) if answer.taskId else None,
                int(time.time()) + TTL,
                fingerprint,
                answer.model_dump_json(),
                owner,
                key,
                revision,
            )
            if not changed:
                raise HTTPException(409, "Session changed")
            return answer.model_dump(mode="json", exclude_none=True)
        except Exception:
            await store.run("release", owner, key, revision)
            raise

    if "text/event-stream" not in request.headers.get("accept", ""):
        return await run()

    async def events():
        """Checked text so far, then the full answer, which replaces it."""
        async for kind, value in progress(run):
            if kind == "draft":
                event, value = "draft", {"text": value}
            elif kind == "done":
                event = "answer"
            else:
                event, value = "error", {"status": getattr(value, "status_code", 503)}
            yield f"event: {event}\ndata: {json.dumps(value)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # Ask proxies to pass each part on at once.
        headers={"X-Accel-Buffering": "no"},
    )
