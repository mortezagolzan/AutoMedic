"""Build and verify the read-only evidence database."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from services.common import ROOT, SEED

SCRIPTS = ("knowledge", "corpus", "recalls")


def seed(db):
    for name in SCRIPTS:
        db.executescript((ROOT / f"data/{name}.sql").read_text())


def memory():
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    seed(db)
    return db


def open_evidence(path: Path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        # Reject stale volumes, partial copies and unreviewed additions.
        records = db.execute("SELECT id, record FROM evidence LIMIT 2").fetchall()
        index = db.execute("SELECT id, codes FROM evidence_fts LIMIT 2").fetchall()
        if (
            db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
            or len(records) != 1
            or records[0][0] != SEED["id"]
            or json.loads(records[0][1]) != SEED
            or len(index) != 1
            or index[0][0] != SEED["id"]
            or json.loads(index[0][1]) != SEED["codes"]
            or any(
                db.execute(
                    "SELECT id FROM evidence_fts WHERE evidence_fts MATCH ?", (code,)
                ).fetchall()
                != [(SEED["id"],)]
                for code in SEED["codes"]
            )
        ):
            raise ValueError("Unexpected evidence database")
        db.row_factory = sqlite3.Row
        return db
    except (sqlite3.Error, ValueError, TypeError):
        db.close()
        raise


def build(path: Path):
    # This runs only at image build time. Never replace an existing database.
    path.touch(exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        seed(db)
    open_evidence(path).close()


if __name__ == "__main__":
    build(Path(sys.argv[1]))
