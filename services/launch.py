"""Start isolated loopback services with short-lived, per-binding secrets."""

import hmac
import os
import re
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from secrets import token_urlsafe

from dotenv import load_dotenv

from services.common import ROOT

GROQ = ("GROQ_API_KEY", "GROQ_MODELS")
# Settings that are not secret, so every service may read them.
SETTINGS = ("SESSION_MINUTES", "CHAT_HISTORY", "WEB_PORT")


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def stack(
    *,
    test=False,
    fixed=False,
    missing=False,
    without_viewer=False,
    without_parts=False,
    without_shops=False,
    trace=None,
    evidence_db=None,
    render=False,
    groq=None,
):
    ports = (
        [port() for _ in range(6)]
        if test and not fixed
        else [int(os.getenv("API_PORT") or 8790) + n for n in range(6)]
    )
    if render:
        ports[0] = int(os.getenv("PORT", "10000"))
        if ports[0] in ports[1:] or not 1024 <= ports[0] <= 65535:
            raise RuntimeError("Invalid public port")
    public, diagnosis, knowledge, visualization, parts, shops = [
        f"http://127.0.0.1:{p}" for p in ports
    ]
    dkey, kkey, vkey, skey, pkey, okey, rkey, mkey = (
        token_urlsafe(32) for _ in range(8)
    )
    base = {
        k: v
        for k, v in os.environ.items()
        if k
        in (
            "PATH",
            "HOME",
            "TMPDIR",
            "LANG",
            "SYSTEMROOT",
            "TEST_BUDGET_FACTOR",
            *SETTINGS,
        )
    }
    base.update(LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    if trace:
        base["M1_TEST_TRACE"] = str(trace)
    # Only Diagnosis receives the Groq key.
    writer = {k: v for k, v in (groq or {}).items() if v}
    if render:
        writer = settings(GROQ)
    mode = "sqlite" if evidence_db is not None else "fixture"
    storage = {"EVIDENCE_DB": str(evidence_db)} if evidence_db is not None else {}
    workers = [
        ("knowledge", ports[2], dict(KNOWLEDGE_KEY=kkey, **storage)),
        (
            "diagnosis",
            ports[1],
            dict(
                DIAGNOSIS_KEY=dkey,
                DIAGNOSIS_URL=diagnosis,
                **writer,
                **(
                    {}
                    if missing
                    else {"KNOWLEDGE_URL": knowledge, "KNOWLEDGE_KEY": kkey}
                ),
            ),
        ),
        (
            "coordinator",
            ports[0],
            {
                "DIAGNOSIS_KEY": dkey,
                "DIAGNOSIS_URL": diagnosis,
                "VISUALIZATION_KEY": vkey,
                "VISUALIZATION_URL": visualization,
                "PARTS_KEY": pkey,
                "PARTS_URL": parts,
                "SHOPS_KEY": rkey,
                "SHOPS_URL": shops,
            },
        ),
    ]
    # The first two have no store. All three start last, so they never delay the chat.
    viewer = (
        "visualization",
        ports[3],
        {
            "VISUALIZATION_KEY": vkey,
            "VISUALIZATION_URL": visualization,
            "SCENE_KEY": skey,
        },
    )
    seller = (
        "parts",
        ports[4],
        {"PARTS_KEY": pkey, "PARTS_URL": parts, "OFFER_KEY": okey},
    )
    finder = (
        "shops",
        ports[5],
        {"SHOPS_KEY": rkey, "SHOPS_URL": shops, "MAP_KEY": mkey},
    )
    helpers = [
        *([] if without_viewer else [viewer]),
        *([] if without_parts else [seller]),
        *([] if without_shops else [finder]),
    ]
    if render:
        mode = "d1"
        origin = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
        url = os.getenv("D1_GATEWAY_URL", "").rstrip("/")
        key = os.getenv("D1_GATEWAY_KEY", "")
        ci = url == "http://127.0.0.1:8787" and not os.getenv("RENDER")
        if not ci and (
            not re.fullmatch(r"https://[a-z0-9-]+[.]onrender[.]com", origin)
            or not re.fullmatch(r"https://[a-z0-9-]+[.][a-z0-9-]+[.]workers[.]dev", url)
        ):
            raise RuntimeError("Expected Render and Workers HTTPS origins")
        if len(key) < 32:
            raise RuntimeError("Set a random D1 gateway secret")
        for name, _, env in (*workers, finder):
            env.update(
                D1_GATEWAY_URL=url + "/",
                D1_ROLE_KEY=hmac.digest(key.encode(), name.encode(), "sha256").hex(),
            )
            if name == "coordinator":
                env.update(PUBLIC_ORIGIN=origin, SERVE_WEB="1", HELPER_WARMUP="90")
    jobs = []
    try:
        deadline = time.monotonic() + (150 if render else 25)
        for name, p, env in [*workers, *helpers]:
            jobs.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "services." + name + ":app",
                        "--host",
                        "0.0.0.0" if render and name == "coordinator" else "127.0.0.1",
                        "--port",
                        str(p),
                        "--no-access-log",
                        "--log-level",
                        "warning",
                    ],
                    env=base | env,
                    cwd=ROOT,
                )
            )
            if render and name in ("visualization", "parts", "shops"):
                continue
            # Bind the public port only after the private services are listening.
            while True:
                if (
                    any(job.poll() is not None for job in jobs)
                    or time.monotonic() > deadline
                ):
                    raise RuntimeError("Services did not start. Check loopback ports.")
                try:
                    with socket.create_connection(("127.0.0.1", p), timeout=0.25):
                        break
                except OSError:
                    time.sleep(0.1)
        yield {
            "jobs": jobs,
            "url": public,
            "diagnosis": diagnosis,
            "knowledge": knowledge,
            "dkey": dkey,
            "kkey": kkey,
            "visualization": visualization,
            "vkey": vkey,
            "skey": skey,
            "parts": parts,
            "pkey": pkey,
            "okey": okey,
            "shops": shops,
            "rkey": rkey,
            "mkey": mkey,
            "mode": mode,
        }
    finally:
        for job in jobs:
            job.terminate()
        for job in jobs:
            try:
                job.wait(timeout=4)
            except subprocess.TimeoutExpired:
                job.kill()
                job.wait()


def settings(names):
    found = {k: os.getenv(k, "").strip() for k in names}
    return {k: v for k, v in found.items() if v}


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if "--render" in sys.argv:
        with stack(render=True) as config:
            # The chat works without the helpers, so only the first three must stay up.
            while all(job.poll() is None for job in config["jobs"][:3]):
                time.sleep(0.5)
            raise RuntimeError("A service exited")
    test = "--preview" in sys.argv
    if not test:
        # A name that is already set in the shell wins. Tests never read this file.
        load_dotenv(ROOT / ".env")
    with stack(
        test=test,
        fixed=True,
        evidence_db=None if test else os.getenv("EVIDENCE_DB") or None,
        groq=None if test else settings(GROQ),
    ) as config:
        print("Evidence source:", config["mode"], flush=True)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("CLOUDFLARE_", "GROQ_"))
        }
        env["VITE_API_BASE_URL"] = config["url"]
        cmd = (
            ["node", "node_modules/vite/bin/vite.js"]
            + (["preview"] if test else [])
            + [
                "apps/web",
                "--base=/AutoMedic/",
                "--host",
                "127.0.0.1",
                "--port",
                "4173" if test else os.getenv("WEB_PORT") or "4173",
                "--strictPort",
            ]
        )
        web = subprocess.Popen(cmd, env=env)
        try:
            web.wait()
        finally:
            web.terminate()
            web.wait()


if __name__ == "__main__":
    main()
