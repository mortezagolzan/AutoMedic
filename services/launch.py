"""Start isolated loopback services with short-lived, per-binding secrets."""

import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from secrets import token_urlsafe

from services.common import ROOT


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def stack(*, test=False, fixed=False, missing=False, trace=None, evidence_db=None):
    ports = [port() for _ in range(3)] if test and not fixed else [8790, 8791, 8792]
    public, diagnosis, knowledge = [f"http://127.0.0.1:{p}" for p in ports]
    dkey, kkey = token_urlsafe(32), token_urlsafe(32)
    base = {
        k: v
        for k, v in os.environ.items()
        if k in ("PATH", "HOME", "TMPDIR", "LANG", "SYSTEMROOT")
    }
    base.update(LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    if trace:
        base["M1_TEST_TRACE"] = str(trace)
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
                **(
                    {}
                    if missing
                    else {"KNOWLEDGE_URL": knowledge, "KNOWLEDGE_KEY": kkey}
                ),
            ),
        ),
        ("coordinator", ports[0], {"DIAGNOSIS_KEY": dkey, "DIAGNOSIS_URL": diagnosis}),
    ]
    jobs = []
    try:
        for name, p, env in workers:
            jobs.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "services." + name + ":app",
                        "--host",
                        "127.0.0.1",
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
        deadline = time.monotonic() + 25
        for p in ports:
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
            "url": public,
            "diagnosis": diagnosis,
            "knowledge": knowledge,
            "dkey": dkey,
            "kkey": kkey,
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


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    test = "--preview" in sys.argv
    with stack(
        test=test, fixed=True, evidence_db=None if test else os.getenv("EVIDENCE_DB")
    ) as config:
        print("Evidence source:", config["mode"], flush=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUDFLARE_")}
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
                "4173",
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
