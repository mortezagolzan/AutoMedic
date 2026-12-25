"""Build and verify the read-only Milestone 1 bulletin database."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from services.common import ROOT, SEED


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
        db.executescript((ROOT / "data/knowledge.sql").read_text())
    open_evidence(path).close()


if __name__ == "__main__":
    build(Path(sys.argv[1]))
