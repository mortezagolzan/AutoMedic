"""Right after a start, the 3D agent may still be loading."""

import asyncio
import time
from uuid import uuid4

import httpx
import pytest


@pytest.mark.parametrize("warmup, tries", [(60, 3), (0, 1)])
def test_a_view_waits_for_the_agent_only_while_it_starts(monkeypatch, warmup, tries):
    for name in ("DIAGNOSIS_KEY", "VISUALIZATION_KEY"):
        monkeypatch.setenv(name, "x")
    from services import coordinator as c
    from services.common import SCENES, Answer, Scene, Step, Text, Turn

    scene = Scene(**SCENES["muffler"])
    calls = []

    class Found:
        data = type(
            "Data", (), {"scene": scene, "steps": [Step(name="x", ms=0, result="x")]}
        )

    class Task:
        artifacts = [type("Artifact", (), {"parts": [Found]})]

    async def call(owner, rpc):
        calls.append(rpc)
        if len(calls) < 3:
            raise httpx.ConnectError("Not listening yet")
        return Task

    monkeypatch.setattr(c.viewer, "call", call)
    monkeypatch.setattr(c, "STARTED", time.monotonic())
    monkeypatch.setattr(c, "WARMUP", warmup)
    turn = Turn(turnId=uuid4(), text="show me the muffler", locale="en-CA")
    answer = Answer(turnId=turn.turnId, status="completed", blocks=[Text(text="Hi.")])
    state = {
        "turn": turn,
        "owner": "a" * 64,
        "context": str(uuid4()),
        "parts": ["muffler"],
        "answer": answer,
    }
    result = c.compose(state | asyncio.run(c.visualize(state)))["answer"]
    assert len(calls) == tries
    assert [b.type for b in result.blocks] == ["text", "scene"][: 2 if warmup else 1]
