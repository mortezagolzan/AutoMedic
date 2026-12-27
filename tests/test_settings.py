"""Settings come from .env locally, and secrets never leave the service that needs them."""

import re
import subprocess
import sys

from services import launch
from services.common import ROOT


def read(code, **env):
    run = [sys.executable, "-c", code]
    done = subprocess.run(run, env=env, cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


def test_settings_change_the_app_and_have_defaults():
    common = "from services.common import HISTORY, TTL; print(HISTORY, TTL)"
    assert read(common) == ["8", "1800"]
    # An empty line in .env means the default.
    assert read(common, CHAT_HISTORY="", SESSION_MINUTES="") == ["8", "1800"]
    assert read(common, CHAT_HISTORY="4", SESSION_MINUTES="5") == ["4", "300"]
    models = "from services.writer import MODELS; print(*MODELS)"
    assert read(models, GROQ_MODELS="one/a, two/b") == ["one/a", "two/b"]


def test_the_example_lists_every_setting_and_no_secret():
    lines = (ROOT / ".env.example").read_text().splitlines()
    found = dict(x.split("=", 1) for x in lines if re.match(r"[A-Z_]+=", x))
    assert {*launch.SETTINGS, "GROQ_API_KEY", "GROQ_MODELS"} <= set(found)
    assert found["GROQ_API_KEY"] == ""
    assert ".env*" in (ROOT / ".gitignore").read_text().splitlines()


def test_only_diagnosis_gets_the_groq_key(monkeypatch):
    started = {}

    class Job:
        def __init__(self, command, env, cwd):
            started[command[3]] = env

        def poll(self):
            return None

        terminate = wait = lambda self, timeout=None: None

    class Connection:
        __enter__ = __exit__ = lambda *args: None

    monkeypatch.setattr(launch.subprocess, "Popen", Job)
    monkeypatch.setattr(
        launch.socket, "create_connection", lambda *a, **k: Connection()
    )
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")
    monkeypatch.setenv("GROQ_API_KEY", "secret")
    monkeypatch.setenv("CHAT_HISTORY", "6")
    with launch.stack(groq=launch.settings(launch.GROQ)):
        pass
    assert len(started) == 6
    for name, env in started.items():
        assert env["CHAT_HISTORY"] == "6"
        assert "CLOUDFLARE_API_TOKEN" not in env
        assert ("GROQ_API_KEY" in env) == (name == "services.diagnosis:app")
