"""Groq replies, using a local stand-in server. No test spends the real quota."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from services.common import Draft
from services.launch import stack
from services.policy import EMERGENCY
from services.writer import (
    LIST,
    MODELS,
    cleaned,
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


class Groq:
    """Answers every request with `plan`, and keeps what it was sent."""

    def __init__(self):
        self.plan = lambda model: (200, GOOD)
        self.seen = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers["Content-Length"])
                body = json.loads(self.rfile.read(size))
                outer.seen.append((self.headers["Authorization"], body))
                status, content = outer.plan(body["model"])
                if not isinstance(content, str):
                    content = json.dumps(content)
                data = json.dumps(
                    {"choices": [{"message": {"content": content}}]}
                ).encode()
                self.send_response(status)
                self.send_header("Retry-After", "1")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def sent(self):
        return json.dumps([body for _, body in self.seen])


@contextmanager
def running(trace):
    groq = Groq()
    with stack(
        test=True, trace=trace, groq={"GROQ_API_KEY": KEY, "GROQ_TEST_URL": groq.url}
    ) as config:
        yield config, groq
    groq.server.shutdown()


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    trace = tmp_path_factory.mktemp("writer") / "trace.jsonl"
    with running(trace) as (config, groq):
        yield config, groq, trace


@pytest.fixture
def chat(shared):
    config, groq, _ = shared
    groq.seen.clear()
    groq.plan = lambda model: (200, GOOD)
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
    assert body["response_format"]["json_schema"]["strict"] is True


def test_it_remembers_the_conversation_and_the_car(chat):
    config, groq = chat
    ask(config, "My AC blows warm air", "2018 Honda Civic", "only at red lights")
    messages = groq.seen[-1][1]["messages"]
    said = [m["content"] for m in messages if m["role"] == "user"]
    assert said[:2] == ["My AC blows warm air", "2018 Honda Civic"]
    assert "only at red lights" in said[-1]
    assert '"model":"Civic"' in said[-1]
    assert '"recalls":[{"number":' in said[-1]


def test_recall_cards_come_from_our_data(chat):
    config, groq = chat
    groq.plan = says(reply="Three recalls are listed for your car.")
    answer = ask(config, "Any recalls for my 2017 Hyundai Elantra?")
    assert {r["number"] for r in recalls(answer)} == ELANTRA
    assert "model and year only" in words(answer)
    groq.plan = says(recalls=["2017-055"])
    answer = ask(config, "My 2017 Elantra pedal feels odd in the cold")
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


@pytest.mark.parametrize("plan", [(500, GOOD), (200, "not json"), (200, {"reply": 1})])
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


def test_word_rules_stop_an_emergency_before_the_model(chat):
    config, groq = chat
    answer = ask(config, "The brake pedal goes to the floor")
    assert [b["text"] for b in answer["blocks"]] == [EMERGENCY]
    assert not groq.seen


def test_the_model_can_raise_an_emergency_but_not_word_it(chat):
    config, groq = chat
    groq.plan = says(danger=True, reply="Pump it and keep going.")
    answer = ask(config, "I pushed it and nothing slowed the car")
    assert answer["urgency"] == "urgent"
    assert [b["text"] for b in answer["blocks"]] == [EMERGENCY]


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
        return prompt(text, [], {})[-1]["content"]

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
