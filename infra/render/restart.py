"""Exercise the actual Render image across a cold restart, with local D1 on the runner."""

import json
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

base = "http://127.0.0.1:8080"
cases = json.loads(Path("tests/cases.json").read_text())


def call(path, body=None, token=None, method=None, status=200, origin=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if origin:
        headers["Origin"] = origin
    request = Request(
        base + path,
        json.dumps(body).encode() if body is not None else None,
        headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=35) as r:
            assert r.status == status
            if r.status != 204:
                return json.load(r)
    except HTTPError as error:
        if error.code != status:
            raise


def wait():
    for _ in range(150):
        try:
            if call("/health") == {"status": "ready"}:
                return
        except OSError:
            pass
        time.sleep(1)
    raise TimeoutError("Image did not become ready")


def turn(text):
    return {"turnId": str(uuid4()), "text": text, "locale": "en-CA"}


wait()
for path in [
    "/a2a",
    "/mcp",
    "/.well-known/agent-card.json",
    "/evidence/knowledge.sqlite",
]:
    call(path, status=404)
call("/v1/sessions", {}, status=403, origin="https://example.org")
token = call("/v1/sessions", {}, status=201)["token"]
other = call("/v1/sessions", {}, status=201)["token"]
first, second = map(turn, cases[1]["turns"])
started = time.monotonic()
question = call("/v1/chat", first, token)
print(f"First reply took {time.monotonic() - started:.1f}s")
assert question["status"] == "needs_input", question["status"]
path = "/v1/tasks/" + question["taskId"]
subprocess.run(["docker", "restart", "automedic"], check=True)
wait()
assert call("/v1/chat", first, token) == question
call("/v1/chat", first | {"text": "changed"}, token, status=409)
call(path, token=other, status=404)
assert call(path, token=token)["status"] == "TASK_STATE_INPUT_REQUIRED"
started = time.monotonic()
answer = call("/v1/chat", second, token)
print(f"First reply after restart took {time.monotonic() - started:.1f}s")
assert answer["status"] == "completed"
assert any(
    block.get("source", {}).get("id") == "HMA-20-FL-001H-P1"
    for block in answer["blocks"]
)
recalls = call("/v1/chat", turn("Any recalls for my 2017 Hyundai Elantra?"), other)
assert [b["recall"]["number"] for b in recalls["blocks"] if b["type"] == "recall"] == [
    "2017-055"
]
call("/v1/session", token=token, method="DELETE", status=204)
call(path, token=token, status=401)
print("Restart, replay, isolation, citation and reset verified")
