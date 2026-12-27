"""Private task handler and deterministic evidence rendering."""

import json
import os
import re
import time
from contextlib import suppress
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from mcp import McpError
from pydantic import TypeAdapter, ValidationError

from services.a2a import CARD, DISCOVERY, Control, Send, Task
from services.common import (
    NOTES,
    RECALL_TOOL,
    SCENES,
    TOOL,
    TTL,
    Query,
    RecallQuery,
    RecallResults,
    Results,
    authorized,
    database,
    progress,
    step,
    trace,
    uid,
)
from services.mcp import tools
from services.policy import (
    missing,
    named,
    named_town,
    part,
    problem,
    wants_prices,
    wants_shop,
    wants_times,
)
from services.store import Store, StoreError
from services.vehicles import models, recognize, related, vin_check
from services.writer import write

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
db = database("diagnosis")
store = Store("diagnosis", db)


@app.exception_handler(StoreError)
async def unavailable(request, exc):
    from fastapi.responses import JSONResponse

    return JSONResponse({"detail": "Storage unavailable"}, status_code=503)


# Late evening in Newfoundland is still the same day in most of Canada.
TODAY = ZoneInfo("America/Toronto")
FIRST_RECALL_YEAR = 2008
COMMERCE = re.compile(
    r"\b(?:prices?|how much|shop|booking|buy|costs?|parts?)\b", re.IGNORECASE
)
calls = TypeAdapter(Send | Control)


def authenticate(request):
    if not authorized(request.headers, "DIAGNOSIS_KEY"):
        raise HTTPException(403)


@app.get(DISCOVERY)
async def card(request: Request):
    authenticate(request)
    trace("agent-card", "discovered")
    return CARD


def count(number, label=""):
    return f"{number} {label}recall{'' if number == 1 else 's'}"


def wanted(facts):
    """Bulletins cover ignition codes. Recalls are looked up only when asked about."""
    bulletin = recall = None
    if facts.system not in ("brakes", "all"):
        with suppress(ValidationError):
            bulletin = Query.model_validate(
                facts.model_dump(exclude={"system", "recalls", "topic"})
            )
    if facts.recalls:
        with suppress(ValidationError):
            recall = RecallQuery(
                year=facts.year,
                make=facts.make,
                model=facts.model,
            )
    return bulletin, recall


async def lookup(bulletin, recall, required=False):
    """Return the bulletin and the recalls. A failed recall check returns None for it."""
    if not bulletin and not recall:
        return None, None
    item = found = None
    async with tools(
        os.environ["KNOWLEDGE_URL"] + "/mcp",
        os.environ["KNOWLEDGE_KEY"],
        {TOOL, RECALL_TOOL},
        15 if store.url else 4,
    ) as call_tool:

        async def call(tool, query):
            return await call_tool(
                tool, {"vehicle": query.model_dump(exclude_none=True)}
            )

        if bulletin:
            items = Results.model_validate(await call(TOOL, bulletin)).bulletins
            item = items[0] if items else None
        if recall:
            try:
                found = RecallResults.model_validate(await call(RECALL_TOOL, recall))
                if any(
                    (r.year, r.make, r.model)
                    != (recall.year, recall.make, recall.model)
                    or (recall.system and r.system != recall.system)
                    for r in found.recalls
                ):
                    raise ValueError("Recall for another vehicle")
            except (ValueError, McpError):
                found = None
                if required:
                    raise
    if item and (
        bulletin.code not in item.codes
        or bulletin.year != item.vehicle["year"]
        or (bulletin.engine and bulletin.engine != item.vehicle["engine"])
        or (bulletin.platform and bulletin.platform not in item.vehicle["platforms"])
    ):
        raise ValueError("Conflicting evidence")
    return item, found


def matching(facts, found):
    """A brake question lists brake recalls and only counts the others."""
    if not found:
        return []
    return [
        r for r in found.recalls if facts.system != "brakes" or r.system == "brakes"
    ]


def recall_answer(facts, query, found):
    """Notes and caveats for the recall part of an answer."""
    label = "brake " if facts.system == "brakes" else ""
    if not query:
        return [
            "I could not match your vehicle to one make, model and year, so I did not check recalls. Try a full name such as 2017 Hyundai Elantra, or search Transport Canada’s recall database."
        ], []
    if query.year < FIRST_RECALL_YEAR:
        return [
            f"This demo has recall data from model year {FIRST_RECALL_YEAR}. Search Transport Canada’s recall database for a {query.year} vehicle."
        ], []
    if not found:
        return ["Recall data is unavailable right now. Please try again later."], []
    car = f"{query.year} {query.make} {query.model}"
    shown = matching(facts, found)
    rest = len(found.recalls) - len(shown)
    notes = [
        f"Transport Canada lists {count(len(shown), label)} for the {car} in this demo’s data."
        if shown
        else f"This demo’s data has no {label}recall for the {car}. That does not mean there are none, and Transport Canada may use a slightly different model name."
    ]
    if rest:
        notes.append(
            f"This car also has {count(rest, 'other ')}. Ask “any recalls?” to see them all."
        )
    if others := related(query.make, query.model, query.year):
        notes.append(
            f"Transport Canada lists these separately: {', '.join(others)}. If yours is one of them, ask again with that name."
        )
    checker = (
        f"{query.make} can check your VIN on its own site"
        if vin_check(query.make)
        else f"A {query.make} dealer can check your VIN"
    )
    caveats = [
        f"This checks model and year only, using data from {found.dataDate}. It cannot tell whether your car is affected or already repaired. {checker}: please don’t enter it here.",
        "Very new recalls may be missing, so others may exist.",
    ]
    if label:
        caveats.insert(
            0,
            "A recall does not show what is causing a noise or symptom. If your brakes feel weak or the pedal changes, avoid driving and arrange a tow.",
        )
    return notes, caveats


def general(text, facts, finding, asking):
    """Add general guidance when no bulletin explains the problem."""
    note = NOTES.get(facts.topic)
    gap = facts.code or facts.topic == "misfire"
    if not note:
        if not asking and not gap and COMMERCE.search(text):
            finding["mechanicQuestion"] = ""
            finding["unknowns"] = [
                "Name the part you want to buy, and I can show example prices and links to stores. Ask for a mechanic and your city to see repair shops. Ask for an appointment to try a practice booking."
            ]
        elif not asking and not gap and (component := named(text)):
            finding["mechanicQuestion"] = ""
            finding["componentIds"] = [component]
            finding["unknowns"] = [
                SCENES[component]["text"],
                "What does the car do, such as a noise, smell, warning light or shake?",
            ]
        elif not asking and not gap:
            finding["mechanicQuestion"] = ""
            finding["unknowns"] = [
                "What problem are you having with your car? Describe what it does, such as a noise, smell, warning light or shake."
            ]
        return finding
    finding["guidance"] = {k: note[k] for k in ("title", "causes", "stop")}
    if asking:
        return finding
    finding["mechanicQuestion"] = note["ask"]
    if not gap:
        finding["unknowns"] = []
    return finding


def evidence(facts, history, recall, source, found):
    """What the model may know. Recall text is shortened: the cards hold the rest."""
    data = {
        "vehicle": {
            k: v
            for k, v in facts.model_dump(exclude_none=True).items()
            if k in ("year", "make", "model", "engine", "code")
        },
        "recallsAsked": facts.recalls,
        "today": f"{datetime.now(TODAY):%A %Y-%m-%d}",
    }
    if facts.recalls and not (facts.year and facts.make and facts.model):
        data["missing"] = missing(facts)
    if facts.make and not facts.model:
        data["modelsOfThisMake"] = models(facts.make, facts.year)[:40]
    if not recall:
        # The driver did not ask, or the car is not known yet.
        pass
    elif recall.year < FIRST_RECALL_YEAR:
        data["recallNote"] = f"Recall data starts at model year {FIRST_RECALL_YEAR}."
    elif found:
        size = 110 if len(found.recalls) > 10 else 260
        data["recallCount"] = len(found.recalls)
        data["recalls"] = [
            {
                "number": r.number,
                "part": r.component,
                "issued": r.issued,
                "about": r.text[:size],
            }
            for r in found.recalls
        ]
        if others := related(recall.make, recall.model, recall.year):
            data["listedSeparately"] = others
    else:
        data["recallNote"] = "Recall data is unavailable right now."
    if source:
        data["usBulletin"] = {
            "title": source.title,
            "summary": source.summary,
            "appliesOnlyTo": "certain US 2017 Elantra AD/ADA with the 2.0 L engine",
            "engineKnown": bool(facts.engine),
        }
    # Once is enough. Sent again, the model repeats the same causes.
    told = any(h.driver and problem(h.text) == facts.topic for h in history)
    if (note := NOTES.get(facts.topic)) and not told:
        data["background"] = {k: note[k] for k in ("title", "causes", "stop")}
    return data


def wants_every_recall(text, facts):
    """A recall question, or the car that answers one. A follow-up needs no full list."""
    return facts.recalls and bool(
        re.search(r"\brecall|\b(?:19|20)\d\d\b", text, re.IGNORECASE)
        or recognize(text, None, None, None)
    )


async def converse(asked, recall, source, found, steps, emit=None):
    """Let the model answer, then attach only evidence we hold ourselves."""
    facts = asked.facts
    data = evidence(facts, asked.history, recall, source, found)
    started = time.monotonic()
    written = await write(asked.text, asked.history, data, emit)
    if os.environ.get("GROQ_API_KEY"):
        result = written.model if written else "No usable reply, so a fixed answer"
        steps.append(step("Reply by Groq", started, result))
    if not written:
        return None
    current = found if recall and recall.year >= FIRST_RECALL_YEAR else None
    every = wants_every_recall(asked.text, facts)
    if every:
        cards = matching(facts, current)
    else:
        # The model may pick up to 5. More means it listed them instead of choosing.
        chosen = set(written.recalls if len(written.recalls) <= 5 else [])
        # Without a recall question, `current` is empty and no card can show.
        cards = [r for r in current.recalls if r.number in chosen] if current else []
    notes = []
    if cards or (every and current):
        notes.append(
            f"Recalls are matched by model and year only, from data dated {found.dataDate}. Newer ones may be missing."
        )
    if source and facts.engine:
        notes.append("Canadian applicability unverified for this US bulletin.")
    return {
        "written": written.model_dump(),
        "possibleCauses": [{"description": source.summary, "sourceIds": [source.id]}]
        if source and facts.engine
        else [],
        "unknowns": [],
        "mechanicQuestion": "",
        "componentIds": written.show,
        "prices": written.prices,
        "shops": written.shops,
        "book": written.book and written.book.model_dump(),
        "notes": notes,
        "recalls": [r.model_dump() for r in cards],
        "sources": [source.model_dump()] if source and facts.engine else [],
    }


async def assess(msg, emit=None):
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

    def working(text):
        update = notice("TASK_STATE_WORKING", text)
        update["taskId"] = update.pop("id")
        emit(update)

    facts = msg.parts[0].data.facts
    steps = []
    started = time.monotonic()
    try:
        bulletin, recall = wanted(facts)
        source, found = await lookup(
            bulletin, recall, required=not bulletin and facts.recalls
        )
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
    if bulletin or recall:
        found_what = ["1 bulletin" if source else "no bulletin"] if bulletin else []
        if recall:
            found_what.append(
                count(len(found.recalls)) if found else "recalls unavailable"
            )
        steps.append(step("Knowledge search (MCP)", started, ", ".join(found_what)))
    if finding := await converse(
        msg.parts[0].data, recall, source, found, steps, working if emit else None
    ):
        finding["steps"] = [s.model_dump() for s in steps]
        return {
            **base,
            "status": {"state": "TASK_STATE_COMPLETED"},
            "artifacts": [{"artifactId": uid(), "parts": [{"data": finding}]}],
        }
    asking = facts.recalls
    if asking and not recall and not msg.taskId:
        return notice("TASK_STATE_INPUT_REQUIRED", missing(facts))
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
    if asking:
        notes, caveats = recall_answer(facts, recall, found)
        finding["notes"] = notes
        finding["recalls"] = [r.model_dump() for r in matching(facts, found)]
        if not bulletin:
            # A recall question alone has no code to explain.
            finding["unknowns"] = []
            finding["mechanicQuestion"] = (
                "Is my car included in this recall, and has the repair been done?"
                if finding["recalls"]
                else "Are there open recalls for my car, and what does inspection show?"
            )
        finding["unknowns"] += caveats
    if not finding["sources"]:
        finding = general(msg.parts[0].data.text, facts, finding, asking)
    history = msg.parts[0].data.history
    if (
        not finding["sources"]
        and not asking
        and (prices := wants_prices(msg.parts[0].data.text, history))
    ):
        finding.pop("guidance", None)
        finding["mechanicQuestion"] = ""
        finding["componentIds"] = []
        finding["prices"] = prices
        finding["unknowns"] = [
            f"I can compare example prices and link to real stores for: {', '.join(prices)}."
        ]
    elif (
        not finding["sources"]
        and not asking
        and (day := wants_times(msg.parts[0].data.text))
    ):
        finding.pop("guidance", None)
        finding["mechanicQuestion"] = ""
        finding["componentIds"] = []
        finding["book"] = day.model_dump()
        if city := named_town(msg.parts[0].data.text):
            finding["shops"] = city
        finding["unknowns"] = [
            "I cannot book for real, but you can try a practice booking. The shops never hear about it."
        ]
    elif (
        not finding["sources"]
        and not asking
        and (city := wants_shop(msg.parts[0].data.text, history))
    ):
        finding.pop("guidance", None)
        finding["mechanicQuestion"] = ""
        finding["componentIds"] = []
        finding["shops"] = city
        finding["unknowns"] = [
            "I can list repair shops from public map data. I do not rate them, so call first."
        ]
    elif component := part(msg.parts[0].data.text):
        finding["componentIds"] = [component]
        if re.match(r"\s*(?:where|show)\b", msg.parts[0].data.text, re.IGNORECASE):
            # They only want to see the part, not a list of faults.
            finding.pop("guidance", None)
        if not finding.get("guidance") and not finding["sources"] and not asking:
            finding["unknowns"] = [SCENES[component]["text"]]
            finding["mechanicQuestion"] = ""
    elif finding.get("guidance") and not asking:
        # Open the view when the problem is described, not again on every later message.
        topic = problem(msg.parts[0].data.text)
        finding["componentIds"] = NOTES.get(topic, {}).get("show", [])
    finding["steps"] = [s.model_dump() for s in steps]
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

    if not store.url:
        with db:
            db.execute("DELETE FROM m1_tasks WHERE expires<=?", (time.time(),))

    async def run(emit=None):
        async def cached():
            if msg:
                return await store.run("message", owner, str(msg.messageId))

        if saved := await cached():
            return result(Task.validate_json(saved["payload"]).model_dump(mode="json"))
        row = await store.run("task", owner, str(ref)) if ref else None
        if ref and (not row or (msg and row["context"] != str(msg.contextId))):
            return error(-32001, "Task not found")
        if call.method == "GetTask":
            return result(Task.validate_json(row["payload"]).model_dump(mode="json"))
        if row and row["state"] != "TASK_STATE_INPUT_REQUIRED":
            return error(-32002 if not msg else -32602, "Task is terminal")
        task = (
            await assess(msg, emit)
            if msg
            else {
                "id": str(ref),
                "contextId": row["context"],
                "status": {"state": "TASK_STATE_CANCELED"},
            }
        )
        typed = Task.validate_python(task)
        payload = typed.model_dump_json()
        expiry = int(time.time()) + TTL
        state = task["status"]["state"]
        message = str(msg.messageId) if msg else None
        if row:
            changed = await store.run(
                "advance",
                state,
                payload,
                expiry,
                message,
                owner,
                str(ref),
                row["version"],
            )
            if not changed:
                if saved := await cached():
                    return result(
                        Task.validate_json(saved["payload"]).model_dump(mode="json")
                    )
                return error(-32602, "Task changed")
        else:
            if saved := await cached():
                return result(
                    Task.validate_json(saved["payload"]).model_dump(mode="json")
                )
            await store.run(
                "insert",
                owner,
                task["id"],
                task["contextId"],
                state,
                payload,
                expiry,
                message,
            )
        return result(task)

    if call.method != "SendStreamingMessage":
        return await run()

    async def events():
        async for kind, value in progress(run):
            if kind == "failed":
                value = error(-32603, "Internal error")
            elif kind == "draft":
                value = {**rpc, "result": {"statusUpdate": value}}
            yield f"data: {json.dumps(value)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
