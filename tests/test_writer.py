"""Groq replies, using a local stand-in server. No test spends the real quota."""

import asyncio
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import httpx
import pytest

from services.common import Draft, database
from services.launch import stack
from services.policy import EMERGENCY
from services.store import Store
from services.writer import (
    LIST,
    MODELS,
    cleaned,
    parse,
    private,
    problems,
    prompt,
    without_side,
)
from tests.test_recalls import ELANTRA, ask, recalls, words

VIN = "KMHD84LF5HU123456"
KEY = "test-key-for-the-stand-in"
GOOD = {
    "reply": "It could be low refrigerant.\n- Look at the cabin filter.",
    "question": "When does it happen?",
    "recalls": [],
    "danger": False,
}


def labelled(
    reply,
    question,
    recalls,
    danger,
    show=(),
    missing=None,
    prices=(),
    shops=None,
    book=None,
):
    return (
        f"DANGER: {'yes' if danger else 'no'}\nSHOW: {', '.join(show) or 'none'}\n"
        f"MISSING: {missing or 'none'}\nPRICES: {', '.join(prices) or 'none'}\n"
        f"SHOPS: {shops or 'none'}\nBOOK: {book or 'none'}\n"
        f"{reply}\n"
        f"QUESTION: {question or 'none'}\nRECALLS: {', '.join(recalls) or 'none'}"
    )


class Groq:
    """Answers every request with `plan`, and keeps what it was sent."""

    def __init__(self):
        self.seen = []
        self.reset()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers["Content-Length"])
                body = json.loads(self.rfile.read(size))
                outer.seen.append((self.headers["Authorization"], body))
                status, content = outer.plan(body["model"])
                if not isinstance(content, str):
                    content = labelled(**content)
                self.send_response(status)
                self.send_header("Retry-After", "1")
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                if status != 200:
                    return
                for i in range(0, len(content), 7):
                    if outer.pause_at and i > outer.pause_at:
                        # Finish only once the test has seen the first part.
                        assert outer.go_on.wait(10)
                    self.event({"delta": {"content": content[i : i + 7]}})
                self.event({"delta": {}, "finish_reason": outer.ending})
                self.wfile.write(b"data: [DONE]\n\n")

            def event(self, choice):
                data = json.dumps({"choices": [choice]})
                self.wfile.write(f"data: {data}\n\n".encode())
                self.wfile.flush()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self):
        self.seen.clear()
        self.plan = lambda model: (200, GOOD)
        self.ending = "stop"
        self.pause_at = 0
        self.go_on = threading.Event()

    def sent(self):
        return json.dumps([body for _, body in self.seen])


@contextmanager
def running(trace, **options):
    groq = Groq()
    keys = {"GROQ_API_KEY": KEY, "GROQ_TEST_URL": groq.url}
    with stack(test=True, trace=trace, groq=keys, **options) as config:
        yield config, groq
    groq.server.shutdown()


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    trace = tmp_path_factory.mktemp("writer") / "trace.jsonl"
    with running(trace) as (config, groq):
        yield config, groq, trace


@pytest.fixture(scope="module")
def another(tmp_path_factory):
    """A second app, because one app allows 30 new chats a minute."""
    trace = tmp_path_factory.mktemp("writer") / "trace.jsonl"
    with running(trace) as (config, groq):
        yield config, groq


@pytest.fixture
def fresh(another):
    config, groq = another
    groq.reset()
    return config, groq


@pytest.fixture
def chat(shared):
    config, groq, _ = shared
    groq.reset()
    return config, groq


def says(**changes):
    return lambda model: (200, GOOD | changes)


def test_the_model_writes_the_reply(chat):
    config, groq = chat
    answer = ask(config, "My AC blows warm air")
    assert answer["model"] == "gpt-oss-120b"
    assert [b["text"] for b in answer["blocks"]] == [
        "It could be low refrigerant.",
        "- Look at the cabin filter.",
        "When does it happen?",
    ]
    ((key, body),) = groq.seen
    assert key == "Bearer " + KEY
    assert body["stream"] is True


def test_it_remembers_the_conversation_and_the_car(chat):
    config, groq = chat
    ask(config, "My AC blows warm air", "2018 Honda Civic", "only at red lights")
    messages = groq.seen[-1][1]["messages"]
    said = [m["content"] for m in messages if m["role"] == "user"]
    assert said == ["My AC blows warm air", "2018 Honda Civic", "only at red lights"]
    facts = messages[-2]["content"]
    assert '"model":"Civic"' in facts
    assert '"recallsAsked":false' in facts
    assert '"recalls":' not in facts


def test_recall_cards_come_from_our_data(chat):
    config, groq = chat
    groq.plan = says(reply="Three recalls are listed for your car.")
    answer = ask(config, "Any recalls for my 2017 Hyundai Elantra?")
    assert {r["number"] for r in recalls(answer)} == ELANTRA
    assert "model and year only" in words(answer)
    groq.plan = says(recalls=["2017-055"])
    car = "Any recalls for my 2017 Hyundai Elantra?"
    answer = ask(config, car, "which one is about the brakes?")
    assert [r["number"] for r in recalls(answer)] == ["2017-055"]


@pytest.mark.parametrize(
    "bad",
    [
        {"recalls": ["2099-999"]},
        {"reply": "Recall 2099-999 is listed for your car."},
        {"reply": "There are 9 recalls listed for it."},
        {"reply": "There are no open recalls for it."},
        {"reply": "It is perfectly safe to drive."},
        {"reply": "See https://example.org for help."},
        {"reply": "That costs about $200."},
        {"reply": "Pads are usually 40 to 80 dollars."},
        {"reply": "Expect around CAD 60 for a set."},
        {"reply": "The parts usually cost a few hundred dollars each."},
        {"reply": "Spin each wheel by hand and listen."},
        {"reply": ""},
    ],
)
def test_a_reply_that_breaks_a_rule_is_never_shown(chat, bad):
    config, groq = chat
    groq.plan = says(**bad)
    answer = ask(config, "My 2017 Elantra AC blows warm")
    assert "model" not in answer
    assert GOOD["question"] not in words(answer)
    assert "2099-999" not in json.dumps(answer)
    assert any(b["type"] == "note" for b in answer["blocks"])


@pytest.mark.parametrize(
    "plan", [(500, GOOD), (200, "not json"), (200, "DANGER: maybe\nHello there.")]
)
def test_an_outage_or_bad_output_leaves_the_fixed_answer(chat, plan):
    config, groq = chat
    groq.plan = lambda model: plan
    answer = ask(config, "Any recalls for my 2017 Elantra?")
    assert "model" not in answer
    assert {r["number"] for r in recalls(answer)} == ELANTRA


def test_daily_limit_uses_the_second_model_then_the_fixed_answer(tmp_path):
    with running(tmp_path / "trace.jsonl") as (config, groq):
        groq.plan = lambda model: (429 if model == MODELS[0] else 200, GOOD)
        assert ask(config, "My AC blows warm air")["model"] == "gpt-oss-20b"
        groq.plan = lambda model: (429, GOOD)
        answer = ask(config, "My AC blows warm air")
        assert "model" not in answer
        assert any(b["type"] == "note" for b in answer["blocks"])


def texts(answer):
    return [b["text"] for b in answer["blocks"] if b["type"] == "text"]


def views(answer):
    return [b["scene"] for b in answer["blocks"] if b["type"] == "scene"]


SINKING = "now when i press the break it goes all the way down! it was fine before"


def test_the_model_decides_what_is_dangerous(fresh):
    config, groq = fresh
    groq.plan = says(danger=True, reply="Pump it and keep going.")
    answer = ask(config, "I pushed it and nothing slowed the car")
    assert answer["urgency"] == "urgent"
    assert texts(answer) == [EMERGENCY]
    assert answer["steps"][-1]["result"] == "Urgent (AI)"
    # The words sound alarming, but the model understood that nothing is wrong now.
    groq.plan = lambda model: (200, GOOD)
    answer = ask(config, "My brakes failed last year and were fixed. AC is warm now")
    assert answer["urgency"] == "unknown"
    assert answer["model"] == "gpt-oss-120b"


CAUSE = "Brake fluid is probably leaking out, so nothing pushes back against the pedal."


def test_an_emergency_explains_the_problem_after_the_warning(fresh):
    config, groq = fresh
    unsafe = "You can drive slowly to a shop."
    groq.plan = says(danger=True, reply=f"{CAUSE} {unsafe}", show=["brake_pedal"])
    answer = ask(config, SINKING)
    assert texts(answer) == [EMERGENCY, CAUSE]
    assert [b["type"] for b in answer["blocks"]] == [
        "text",
        "text",
        "scene",
        "question",
    ]
    assert answer["urgency"] == "urgent"
    # The warning and the words come again, but not the same view.
    answer = ask(config, SINKING, "what now?")
    assert texts(answer) == [EMERGENCY, CAUSE]
    assert not views(answer)
    # The model sees what it said itself, without the warning.
    earlier = [m["content"] for m in groq.seen[-1][1]["messages"]]
    (said,) = [m for m in earlier if m.startswith("DANGER: yes\nSHOW: brake_pedal")]
    assert CAUSE in said and EMERGENCY not in said


def test_the_warning_streams_before_the_explanation(fresh):
    config, groq = fresh
    groq.plan = says(danger=True, reply=f"{CAUSE} Look for puddles while parked.")
    events = stream(config, SINKING)
    drafts = [data["text"] for name, data in events if name == "draft"]
    assert drafts[0] == EMERGENCY
    assert all(d.startswith(EMERGENCY) for d in drafts)
    assert CAUSE in drafts[-1]


def test_an_emergency_shows_the_warning_then_the_view(fresh):
    config, groq = fresh
    groq.plan = says(danger=True, reply="", show=["brake_pedal", "brake_line"])
    answer = ask(config, SINKING)
    assert [b["type"] for b in answer["blocks"]] == ["text", "scene"]
    (scene,) = views(answer)
    assert (scene["assembly"], scene["focus"]) == ("brake_hydraulics", "brake_pedal")
    assert not views(ask(config, SINKING, "what now?"))
    earlier = [m["content"] for m in groq.seen[-1][1]["messages"]]
    assert any(m.startswith("DANGER: yes\nSHOW: brake_pedal") for m in earlier)


@pytest.mark.parametrize(
    "content",
    [
        # Cut off, against the layout, or with words that are never shown.
        "DANGER: yes",
        "DANGER: yes\nIt is safe to drive. See https://example.org",
        "**DANGER:** yes\nSHOW: none\n",
    ],
)
def test_a_danger_verdict_is_never_lost(fresh, content):
    config, groq = fresh
    groq.plan = lambda model: (200, content)
    answer = ask(config, "something feels very wrong")
    assert answer["urgency"] == "urgent"
    assert texts(answer) == [EMERGENCY]


def test_words_decide_only_when_the_model_gives_no_answer(fresh):
    config, groq = fresh
    groq.plan = lambda model: (500, GOOD)
    answer = ask(config, SINKING)
    assert answer["urgency"] == "urgent"
    assert [b["type"] for b in answer["blocks"]] == ["text"]
    assert answer["steps"][-1]["result"] == "Urgent (backup word list)"


def test_a_missing_view_is_reported_without_the_drivers_words(shared, chat):
    config, groq = chat
    groq.plan = says(
        missing="turbocharger | No 3D view of that yet, I will report it.",
        reply="A turbo can whine when its bearings wear down over the years.",
    )
    answer = ask(config, "I am Sam and my turbo whines", "and now?")
    assert not views(answer)
    assert texts(answer)[-1] == "No 3D view of that yet, I will report it."
    assert answer["steps"][-1]["result"] == "turbocharger: Reported"
    events = [json.loads(line) for line in shared[2].read_text().splitlines()]
    wishes = [e for e in events if e["method"] == "wish"]
    assert wishes[-1] == {
        "method": "wish",
        "status": "saved",
        "evidence": "turbocharger",
    }
    earlier = [m["content"] for m in groq.seen[-1][1]["messages"]]
    assert any("\nMISSING: turbocharger\n" in m for m in earlier)


def test_wishes_are_counted_once_per_part():
    db = database("coordinator")
    store = Store("coordinator", db)
    for part in ("turbocharger", "clutch", "turbocharger"):
        asyncio.run(store.run("wish", part))
    rows = db.execute("SELECT part,times FROM view_wishes ORDER BY part").fetchall()
    assert [tuple(r) for r in rows] == [("clutch", 1), ("turbocharger", 2)]


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ("MISSING: Turbocharger.", "turbocharger"),
        ("MISSING: none", None),
        ("", None),
        # Already in the library, or more than a part name.
        ("MISSING: brake pads", None),
        ("MISSING: call 416-555-0123", None),
        ("MISSING: the driver Sam says that the car is loud", None),
    ],
)
def test_only_a_short_part_name_is_reported(line, found):
    text = f"DANGER: no\nSHOW: none\n{line}\nHi.\nQUESTION: none\nRECALLS: none"
    draft = parse(text)
    assert draft.missing == found
    # Without a sentence from the model, the app still tells the driver.
    assert draft.reply == (
        f"Hi.\nI can't show the {found} in 3D yet, but I'll report it so it can be added."
        if found
        else "Hi."
    )


def test_personal_details_never_reach_the_model_or_the_trace(shared, chat):
    config, groq = chat
    ask(
        config,
        f"VIN {VIN}, me@example.org, 416-555-0123, M5V 2T6. AC blows warm",
        "still warm",
    )
    everything = groq.sent() + shared[2].read_text()
    for secret in (VIN, "me@example.org", "555-0123", "M5V 2T6", KEY):
        assert secret not in everything
    assert groq.sent().count("[VIN removed]") == 2


def test_only_the_service_that_writes_gets_the_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    with stack(test=True) as config:
        # A test run ignores a real key in the environment.
        assert "model" not in ask(config, "My AC blows warm air")


def test_rules_checked_directly():
    data = {"recalls": [{"number": "2017-055"}, {"number": "2017-193"}]}

    def check(text, data=data):
        return problems(
            Draft(reply=text, question=None, recalls=[], danger=False), data
        )

    assert check("Two recalls are listed for it.") is None
    assert check("It has 2 brake recalls, such as 2017-055.") is None
    assert check("It has three recalls.") == "recall count"
    assert check("Two recalls are listed.", {}) == "recalls were not checked"
    assert (
        check("No recalls are listed, but others may exist.", {"recalls": []}) is None
    )
    assert check("The 2022 Ford F-150 recalls cover many parts.") is None
    assert check("The 2022 Ford F\u2011150 recalls cover many parts.") is None
    assert check("I can’t judge whether it is safe to drive from here.") is None
    assert check("It is not safe to drive.") is None
    for unsafe in (
        "Give each wheel a gentle wiggle.",
        "Feel the compressor pulley for movement when the AC is on.",
        "You could touch the upper radiator hose.",
        "Gently shake the wheel by hand.",
        "You could swap the front tires.",
        "It’s safe to drive.",
        "It is not leaking, so it is safe to drive.",
        "If it sounds quiet, it's fine to keep driving.",
        "The car should be okay to drive home.",
    ):
        assert check(unsafe) == "wording"
    assert private("2017 Elantra 2.0 L P0302, 120000 km") == (
        "2017 Elantra 2.0 L P0302, 120000 km"
    )


def test_only_the_bad_sentence_is_removed():
    data = {"recallCount": 1, "recalls": [{"number": "2024-001"}]}

    def fix(reply, question=None, recalls=()):
        draft = Draft(
            reply=reply, question=question, recalls=list(recalls), danger=False
        )
        return cleaned(draft, data)

    good = "A hum that rises with speed may come from worn tires or a wheel bearing."
    fixed = fix(
        f"{good} It is safe to drive. Recall 2099-123 covers it.\n- Check tire wear.",
        "Is it fine to drive?",
        ["2024-001", "2099-123"],
    )
    assert fixed.reply == f"{good}\n- Check tire wear."
    assert fixed.question is None
    assert fixed.recalls == ["2024-001"]
    assert fix("It is safe to drive. Bye.") is None


def test_a_driving_question_is_pointed_out_to_the_model():
    def last(text):
        return prompt(text, [], {})[-2]["content"]

    assert "REMINDER" in last("It hums. Can I keep driving?")
    assert "REMINDER" in last("is it safe to drive like this")
    assert "REMINDER" not in last("It hums when driving uphill.")


def test_a_list_on_one_line_is_split():
    text = "It could be: - Worn tires. - A bearing. The left - or right - side."
    assert LIST.sub("\n- ", text) == (
        "It could be:\n- Worn tires.\n- A bearing. The left - or right - side."
    )


def test_a_faulty_side_is_not_guessed():
    reply = "It may be a front‑right wheel bearing, or trim on the right side."
    said = "It gets quieter when I turn left"
    assert without_side(reply, said) == "It may be a wheel bearing, or trim."
    assert without_side(reply, "My front right wheel hums") == reply


def test_recall_cards_are_not_repeated_under_later_messages(chat):
    config, groq = chat
    groq.plan = says(reply="These are listed for your car.")
    car = "2017 Hyundai Elantra"
    assert {r["number"] for r in recalls(ask(config, "any recalls?", car))} == ELANTRA
    later = ask(config, f"Any recalls for my {car}?", "how much would a repair cost?")
    assert recalls(later) == []
    again = ask(config, f"Any recalls for my {car}?", "thanks", "show the recalls")
    assert {r["number"] for r in recalls(again)} == ELANTRA


GLAD = "Glad to hear it! I am here if you need me."
LONG = "Warm air may come from low refrigerant or a compressor that does not engage."


def stream(config, *turns, seen=None):
    """Every event of the last turn. `seen` runs after each one."""
    with httpx.Client(base_url=config["url"], trust_env=False, timeout=15) as client:
        token = client.post("/v1/sessions").raise_for_status().json()["token"]
        for text in turns:
            events = []
            with client.stream(
                "POST",
                "/v1/chat",
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "text/event-stream",
                },
                json={"turnId": str(uuid4()), "text": text, "locale": "en-CA"},
            ) as response:
                assert response.headers["content-type"].startswith("text/event-stream")
                for line in response.iter_lines():
                    if line.startswith("event: "):
                        name = line.removeprefix("event: ")
                    elif line.startswith("data: "):
                        events.append((name, json.loads(line.removeprefix("data: "))))
                        if seen:
                            seen(events[-1])
        return events


def test_checked_sentences_arrive_before_the_reply_is_finished(chat):
    config, groq = chat
    unsafe = "It is safe to drive."
    groq.plan = says(
        reply=f"{LONG} {unsafe} Ask for a pressure test.\n- Check the fan."
    )
    # Groq stops inside the second sentence until the first one has arrived here.
    groq.pause_at = labelled(f"{LONG} ", None, [], False).index(LONG) + len(LONG) + 8
    events = stream(config, "My AC blows warm air", seen=lambda e: groq.go_on.set())
    assert events[0] == ("draft", {"text": LONG})
    assert [name for name, _ in events].count("answer") == 1
    assert events[-1][0] == "answer"
    assert unsafe not in json.dumps(events)
    shown = [b["text"] for b in events[-1][1]["blocks"]]
    assert shown[:2] == [f"{LONG} Ask for a pressure test.", "- Check the fan."]


def test_a_reply_cut_off_midway_is_replaced_by_the_fixed_answer(chat):
    config, groq = chat
    groq.plan = says(reply=f"{LONG} {LONG}")
    groq.ending = "length"
    events = stream(config, "My AC blows warm air")
    assert events[0][0] == "draft"
    assert events[-1][0] == "answer"
    assert "model" not in events[-1][1]
    assert any(b["type"] == "note" for b in events[-1][1]["blocks"])


def test_the_labelled_reply_is_read_strictly():
    draft = parse(labelled("Hi.\n- One.", None, ["2024-001", "2024-002"], False))
    assert (draft.reply, draft.question) == ("Hi.\n- One.", None)
    assert draft.recalls == ["2024-001", "2024-002"]
    assert parse("DANGER: yes\nStop now.").danger is True
    assert (
        parse("DANGER: no  \nHi.  \n\nQUESTION: null  \nRECALLS: n/a").question is None
    )
    for bad in ("Hi.", "DANGER: maybe\nHi.", ""):
        with pytest.raises(ValueError, match="layout"):
            parse(bad)


def test_the_model_cannot_bring_up_recalls_by_itself(fresh):
    config, groq = fresh
    car = "2022 Ford F-150"
    recall = recalls(ask(config, f"{car} recalls?"))[0]["number"]
    extra = f"Recall {recall} may matter. There are recalls for this truck."
    groq.plan = says(reply=f"{LONG} {extra}", recalls=[recall])
    for turns in ((f"My {car} AC blows warm",), (f"{car} recalls?", "it has rust")):
        answer = ask(config, *turns)
        assert answer["model"] == "gpt-oss-120b"
        assert not recalls(answer)
        assert "recall" not in json.dumps(answer).lower()


def test_the_model_decides_what_to_ask(fresh):
    config, groq = fresh
    groq.plan = says(reply=GLAD, question=None)
    assert words(ask(config, "hi", "nothing")) == GLAD
    messages = groq.seen[-1][1]["messages"]
    # A plain chat: its own reply, the facts, then the driver's words alone.
    assert messages[1]["content"] == "hi"
    assert GLAD in messages[2]["content"]
    assert messages[3]["role"] == "system"
    assert messages[4] == {"role": "user", "content": "nothing"}
    # It is told what is missing only when a recall question needs the car.
    assert '\\"missing\\":' not in groq.sent()
    ask(config, "Any recalls?")
    assert '\\"missing\\"' in groq.sent()


def test_one_question_is_asked_once(fresh):
    config, groq = fresh
    groq.plan = says(reply="Hi! What problem are you having with your car?")
    answer = ask(config, "hi")
    assert words(answer).count("?") == 1


def test_a_short_limit_is_waited_out(tmp_path):
    with running(tmp_path / "trace.jsonl") as (config, groq):
        # Both models are busy once, then free again a second later.
        groq.plan = lambda model: (429 if len(groq.seen) <= 2 else 200, GOOD)
        assert ask(config, "My AC blows warm air")["model"] == "gpt-oss-120b"
        assert len(groq.seen) == 3


def test_background_is_sent_once(fresh):
    config, groq = fresh
    ask(config, "My AC blows warm air", "since last week")
    first, second = (body["messages"][-2]["content"] for _, body in groq.seen)
    assert '"background"' in first
    assert '"background"' not in second


def test_the_model_opens_a_view_and_highlights_parts(fresh):
    config, groq = fresh
    groq.plan = says(reply=LONG, show=["pads", "rotor", "caliper"])
    events = stream(config, "grinding noise when I brake softly")
    answer = events[-1][1]
    # Nothing internal reaches the page while the reply is being written.
    assert "SHOW" not in json.dumps(events)
    (scene,) = [b["scene"] for b in answer["blocks"] if b["type"] == "scene"]
    assert scene["focus"] == "pads"
    assert scene["highlight"] == ["rotor", "caliper"]
    names = [s["name"] for s in answer["steps"]]
    assert "Reply by Groq" in names
    groq.plan = says(reply=LONG)
    # The model is told which view it already opened.
    ask(config, "grinding noise when I brake softly", "since last week")
    assert "SHOW: none" in groq.seen[-1][1]["messages"][2]["content"]
    groq.plan = says(reply=LONG, show=["pads", "rotor"])
    ask(config, "grinding noise when I brake softly", "since last week")
    assert "SHOW: pads, rotor" in groq.seen[-1][1]["messages"][2]["content"]
    groq.plan = says(reply=LONG)
    quiet = ask(config, "where is the caliper?")
    # With the model available, only the model decides.
    assert not [b for b in quiet["blocks"] if b["type"] == "scene"]


def test_the_same_view_is_not_opened_twice(fresh):
    config, groq = fresh
    first, more = "grinding noise when I brake", "is this the only problem I may have?"

    def scene_focus(*turns):
        blocks = ask(config, *turns)["blocks"]
        return [b["scene"]["focus"] for b in blocks if b["type"] == "scene"]

    def then(**changes):
        # The first message opens a view, and the next reply is the one to test.
        def plan(model):
            opening = len(groq.seen[-1][1]["messages"]) == 3
            show = {"show": ["pads", "rotor", "caliper"]}
            return 200, GOOD | (show if opening else {"reply": LONG} | changes)

        groq.plan = plan

    then(show=["pads", "rotor"], reply=LONG + " See the view below.")
    answer = ask(config, first, more)
    assert "scene" not in [b["type"] for b in answer["blocks"]]
    # Nothing points to a view that is not there.
    assert "view below" not in words(answer)
    data = groq.seen[-1][1]["messages"][-2]["content"]
    assert '"viewsOpen":["pads","rotor","caliper"]' in data
    # In another order it is still the same picture.
    then(show=["rotor", "pads"])
    assert scene_focus(first, more) == []
    # The model reopens it on purpose when the driver asks, and new parts always open.
    then(show=["caliper"])
    assert scene_focus(first, "what does the caliper do?") == ["caliper"]
    then(show=["pads"])
    assert scene_focus(first, more) == []
    then(show=["again pads"])
    assert scene_focus(first, "show me the pads again") == ["pads"]
    then(show=["wheel_bearing"])
    assert scene_focus(first, "could it be the bearing?") == ["wheel_bearing"]


def test_a_driver_who_forgot_the_model_gets_names_from_our_data(fresh):
    config, groq = fresh
    ask(config, "any recall for my volvo 2020?", "I can't remember the model")
    data = json.loads(groq.seen[-1][1]["messages"][-2]["content"].split("\n")[1])
    assert "XC90" in data["modelsOfThisMake"]
    assert not any("Polestar" in m for m in data["modelsOfThisMake"])
    ask(config, "any recall for my 2020 Volvo XC90?")
    assert "modelsOfThisMake" not in groq.seen[-1][1]["messages"][-2]["content"]
