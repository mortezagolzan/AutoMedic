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
from typing import Literal, TypedDict
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from services.a2a import (
    BookingClient,
    CompleteTask,
    Control,
    DiagnosisClient,
    PartsClient,
    ShopsClient,
    VisualizationClient,
    booking_message,
    parts_message,
    send_message,
    shops_message,
    show_message,
)
from services.common import (
    HISTORY,
    SCENES,
    TTL,
    Answer,
    Appointment,
    BookingBlock,
    BookingResult,
    Facts,
    Line,
    NoteBlock,
    OffersBlock,
    Place,
    RecallBlock,
    SceneBlock,
    ShopsBlock,
    Source,
    Text,
    Turn,
    Visit,
    database,
    progress,
    step,
    trace,
    uid,
)
from services.policy import (
    EMERGENCY,
    carried,
    extract,
    missing,
    shop_plan,
    table,
    urgent,
)
from services.store import Store, StoreError
from services.writer import private

db = database("coordinator")
store = Store("coordinator", db)
agent = DiagnosisClient()
viewer = VisualizationClient()
seller = PartsClient()
finder = ShopsClient()
planner = BookingClient()
# These three start last, so right after a start they may need a moment.
STARTED = time.monotonic()
WARMUP = float(os.environ.get("HELPER_WARMUP", "0"))
PATIENCE = 20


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
origins = [
    os.getenv("PUBLIC_ORIGIN")
    or "http://127.0.0.1:" + (os.getenv("WEB_PORT") or "4173")
]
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
    parts: list[str]
    missing: str | None
    prices: list[str]
    # The prices wait until the driver names the car.
    waiting: bool
    shops: str | None
    view: tuple
    places: tuple
    book: Visit | None
    calendar: tuple
    offers: tuple


async def wish(part):
    """Note a 3D view that drivers need and we do not have. Never delays an answer."""
    try:
        await store.run("wish", part)
        trace("wish", "saved", evidence=part)
        return "Reported"
    except StoreError:
        trace("wish", "unavailable", evidence=part)
        return "Could not be saved"


def remember(facts, history, turn, answer, **noted):
    """Facts and the last few lines, kept only until the session ends or is reset."""
    texts = [b.text for b in answer.blocks if isinstance(b, Text)]
    # The model should see its own words, not the warning the app added.
    said = "\n".join([t for t in texts if t != EMERGENCY] or texts)
    lines = [*history, Line(driver=True, text=private(turn.text))]
    if said:
        show = [
            part
            for b in answer.blocks
            if isinstance(b, SceneBlock)
            for part in (b.scene.focus, *b.scene.highlight)
        ]
        lines.append(
            Line(
                driver=False,
                text=private(said)[:700],
                show=show,
                danger=answer.urgency == "urgent",
                **noted,
            )
        )
    return json.dumps(
        facts.model_dump(exclude_none=True)
        | {"history": [h.model_dump() for h in lines[-HISTORY:]]}
    )


def recall_memory(saved):
    data = json.loads(saved)
    return [Line.model_validate(h) for h in data.pop("history", [])], (
        Facts.model_validate(data)
    )


def read(state: State):
    return {"facts": extract(state["turn"].text, state["facts"])}


def warning(turn):
    """The reviewed warning alone, for when the model gave no answer."""
    return Answer(
        turnId=turn.turnId,
        status="completed",
        urgency="urgent",
        blocks=[Text(text=EMERGENCY)],
    )


def safety(turn, answer, by_model):
    """The model decides what is dangerous. Words decide only if it gave no answer."""
    started = time.monotonic()
    if not by_model and urgent(turn.text):
        answer = warning(turn)
    danger = answer.urgency == "urgent"
    if danger:
        trace("safety", "urgent")
    result = "Urgent" if danger else "No danger found"
    judge = "AI" if by_model else "backup word list"
    return answer, step("Safety check", started, f"{result} ({judge})")


def conversation(turn, f):
    """The model's words, then cards that come only from our own data."""
    w = f.written
    # In an emergency the reviewed warning comes first, whatever the model wrote.
    blocks = [Text(text=EMERGENCY)] if w.danger else []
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
        urgency="urgent" if w.danger else "unknown",
        model=w.model,
        blocks=blocks,
    )


def shown(finding):
    return [c for c in finding.componentIds if c in SCENES]


async def diagnose(state: State):
    """Ask Diagnosis, then note which parts it wants shown and what each stage did."""
    started = time.monotonic()
    answer, parts, prices, city, book, inner, written = await delegate(state)
    result = {
        "completed": "Answered",
        "partial": "Answered in part",
        "needs_input": "Asked a question",
        "unavailable": "Unavailable",
    }[answer.status]
    stage = step("Diagnosis agent (A2A)", started, result)
    answer, check = safety(state["turn"], answer, bool(written))
    answer.steps = [stage, *inner, check]
    if not written and answer.urgency == "urgent":
        parts = []
    absent = written.missing if written else None
    if absent:
        started = time.monotonic()
        result = await wish(absent)
        answer.steps.append(step("Missing 3D view", started, f"{absent}: {result}"))
    facts = state["facts"]
    danger = answer.urgency == "urgent"
    car = facts.year and facts.make and facts.model
    plan = table(prices, danger, car, state["history"])
    if plan == "wait" or (danger and not written):
        prices, plan = [], None
    if plan == "ask" and not any(b.type == "question" for b in answer.blocks):
        answer.blocks.append(Text(type="question", text=missing(facts)))
    book, city = carried(book, city, state["history"])
    where = shop_plan(city, danger, state["history"])
    if where == "wait" or (danger and not written):
        city = where = None
    if where == "ask":
        city = "ask"
        answer.needs = "city"
    if where == "ask" and not any(b.type == "question" for b in answer.blocks):
        answer.blocks.append(Text(type="question", text="Which city are you in?"))
    if not city:
        book = None
    return {
        "answer": answer,
        "parts": parts,
        "missing": absent,
        "prices": prices,
        "waiting": plan == "ask",
        "shops": city,
        "book": book,
    }


async def consult(name, client, owner, rpc, block):
    """One helper's card and steps. If it fails, the answer still stands without it."""
    started = time.monotonic()
    try:
        while True:
            try:
                task = await client.call(owner, rpc)
                break
            except (httpx.HTTPError, TimeoutError, ValueError, TypeError):
                now = time.monotonic()
                if now > STARTED + WARMUP or now > started + PATIENCE:
                    raise
                await asyncio.sleep(0.5)
        found = task.artifacts[0].parts[0].data
        card, result = block(found)
        return [card], [step(name, started, result), *found.steps]
    except (
        httpx.HTTPError,
        ValueError,
        TypeError,
        TimeoutError,
        KeyError,
        AttributeError,
    ):
        trace(name, "unavailable")
        return [], [step(name, started, "Unavailable")]


async def visualize(state: State):
    main, *others = state["parts"]
    rpc = show_message(state["turn"].turnId, state["context"], main, others[:3])
    view = await consult(
        "Visualization agent (A2A)",
        viewer,
        state["owner"],
        rpc,
        lambda found: (SceneBlock(scene=found.scene), found.scene.name),
    )
    return {"view": view}


async def shop(state: State):
    rpc = parts_message(
        state["turn"].turnId, state["context"], state["prices"], state["facts"]
    )
    offers = await consult(
        "Parts agent (A2A)",
        seller,
        state["owner"],
        rpc,
        lambda found: (
            OffersBlock(offers=found.offers),
            ", ".join(q.part for q in found.offers.quotes)[:80],
        ),
    )
    if not offers[0]:
        offers = [Text(text="Prices are unavailable right now.")], offers[1]
    return {"offers": offers}


async def locate(state: State):
    turn = state["turn"]
    rpc = shops_message(turn.turnId, state["context"], state["shops"], turn.near)
    places = await consult(
        "Shops agent (A2A)",
        finder,
        state["owner"],
        rpc,
        lambda answer: (
            ShopsBlock(found=answer.found),
            f"{len(answer.found.shops)} shops",
        ),
    )
    if not places[0]:
        places = [Text(text="The shop list is unavailable right now.")], places[1]
    return {"places": places}


async def schedule(state: State):
    """The practice calendar. It only shows times: a click on the page does the rest."""
    turn, book = state["turn"], state["book"]
    asked = Appointment(
        action="times",
        place=Place(city=state["shops"], near=turn.near),
        named=book.shop,
    )

    def block(found):
        if found.outcome.problem == "nowhere":
            text = f"I have no shops listed for {state['shops']}, so I cannot open the practice calendar there."
            return Text(text=text), "No shops there"
        times = found.outcome.times.model_copy(
            update={"day": book.day, "service": book.service}
        )
        return BookingBlock(times=times), f"{len(times.garages)} shops"

    calendar = await consult(
        "Shops agent (A2A)",
        planner,
        state["owner"],
        booking_message(turn.turnId, state["context"], asked),
        block,
    )
    if not calendar[0]:
        text = "The practice calendar is unavailable right now."
        calendar = [Text(text=text)], calendar[1]
    return {"calendar": calendar}


def helpers_for(state: State):
    """The helpers this answer needs. They run at the same time."""
    wanted = [
        *(["visualization"] if state["parts"] else []),
        *(["parts"] if state["prices"] and not state["waiting"] else []),
        # The calendar lists the same shops, so one of the two is enough.
        *(
            ["booking" if state["book"] else "shops"]
            if state["shops"] not in (None, "ask")
            else []
        ),
    ]
    return wanted or "compose"


def compose(state: State):
    """Put the helpers' cards after the words and before any other card or question."""
    answer = state["answer"]
    at = next(
        (i for i, b in enumerate(answer.blocks) if b.type != "text"),
        len(answer.blocks),
    )
    for cards, steps in filter(
        None, (state.get(k) for k in ("view", "offers", "places", "calendar"))
    ):
        answer.blocks[at:at] = cards
        at += len(cards)
        answer.steps += steps
    return {"answer": answer}


async def delegate(state: State):
    """Diagnosis's answer, the parts to show, the parts to price, the city for a shop,
    the day for a booking, its own stages, and what the model wrote, if anything."""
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
                return (
                    conversation(turn, f),
                    shown(f),
                    f.prices,
                    f.shops,
                    f.book,
                    f.steps,
                    f.written,
                )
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
            return (
                Answer(
                    turnId=turn.turnId,
                    status="completed" if f.sources or f.recalls else "partial",
                    blocks=blocks,
                ),
                shown(f),
                f.prices,
                f.shops,
                f.book,
                f.steps,
                None,
            )
        if task.status.state == "TASK_STATE_INPUT_REQUIRED":
            return (
                Answer(
                    turnId=turn.turnId,
                    status="needs_input",
                    taskId=task.id,
                    blocks=[
                        Text(type="question", text=task.status.message.parts[0].text)
                    ],
                ),
                [],
                [],
                None,
                None,
                [],
                None,
            )
    except (httpx.HTTPError, ValueError, TypeError, TimeoutError, KeyError):
        trace("diagnosis", "unavailable")
    return (
        Answer(
            turnId=turn.turnId,
            status="unavailable",
            blocks=[
                Text(
                    text="Source unavailable. Please try again later or ask a technician."
                )
            ],
        ),
        [],
        [],
        None,
        None,
        [],
        None,
    )


graph = StateGraph(State)
graph.add_node("read", read)
graph.add_node("diagnosis", diagnose)
graph.add_edge(START, "read")
graph.add_edge("read", "diagnosis")
graph.add_node("visualization", visualize)
graph.add_node("parts", shop)
graph.add_node("shops", locate)
graph.add_node("booking", schedule)
graph.add_node("compose", compose)
graph.add_conditional_edges(
    "diagnosis", helpers_for, ["visualization", "parts", "shops", "booking", "compose"]
)
graph.add_edge("visualization", "compose")
graph.add_edge("parts", "compose")
graph.add_edge("shops", "compose")
graph.add_edge("booking", "compose")
graph.add_edge("compose", END)
workflow = graph.compile()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


# Raised only while the browser tests run, which open many chats from one address.
ROOM = int(os.environ.get("TEST_BUDGET_FACTOR", "1"))


def budget(key, maximum):
    minute = int(time.time()) // 60
    with db:
        changed = db.execute(
            "INSERT INTO budget_counters VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET used=used+1 WHERE used<?",
            (f"{key}:{minute}", (minute + 1) * 60, maximum * ROOM),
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
            # A 3D view that rests is shown as a data: picture.
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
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


async def read_body(request):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 8192:
            raise HTTPException(413)
        body.extend(chunk)
    return bytes(body)


@app.post("/v1/appointments/{action}")
async def appointment(
    action: Literal["refresh", "review", "review-cancel", "confirm", "cancel"],
    request: Request,
):
    """The page's own buttons. No chat message can reach this."""
    body = await read_body(request)
    row = await session(request)
    budget(row["owner"] + "/booking", 20)
    try:
        asked = Appointment.model_validate({**json.loads(body), "action": action})
    except (ValidationError, ValueError, TypeError):
        raise HTTPException(400, "Invalid request") from None
    try:
        task = await planner.call(
            row["owner"], booking_message(uid(), row["context"], asked)
        )
        found = task.artifacts[0].parts[0].data
        if not isinstance(found, BookingResult):
            raise TypeError("Unexpected result")
    except (httpx.HTTPError, ValueError, TypeError, TimeoutError, AttributeError):
        trace("booking", "unavailable")
        raise HTTPException(503, "Booking unavailable") from None
    outcome = found.outcome.model_dump(mode="json", exclude_none=True)
    return JSONResponse(outcome, status_code=409 if found.outcome.problem else 200)


@app.post("/v1/chat")
async def chat(request: Request):
    body = await read_body(request)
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
            return warning(turn).model_dump(exclude_none=True)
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
                remember(
                    result["facts"],
                    history,
                    turn,
                    answer,
                    missing=result["missing"],
                    prices=result["prices"],
                    waiting=result["waiting"],
                    shops=result["shops"],
                    book=result["book"],
                ),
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
