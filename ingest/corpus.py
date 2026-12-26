"""Load snapshots as versions, switch between them and look up recalls."""

import json

from ingest.recalls import ROOT, canonical
from ingest.recalls import version as content_version


def prepare(db):
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript((ROOT / "data/corpus.sql").read_text())


def load(db, snapshot):
    """Import and activate a snapshot. Repeating an import changes nothing."""
    manifest, records = snapshot["manifest"], snapshot["records"]
    source, version = manifest["source"], manifest["version"]
    if content_version(records) != version:
        raise ValueError("Snapshot does not match its version")
    with db:
        new = db.execute(
            "INSERT OR IGNORE INTO corpus_versions VALUES(?,?,?,?)",
            (source, version, len(records), canonical(manifest)),
        ).rowcount
        if new:
            db.executemany(
                "INSERT INTO recalls VALUES(?,?,?)",
                [(version, r["id"], canonical(r)) for r in records],
            )
            db.executemany(
                "INSERT INTO recall_vehicles VALUES(?,?,?,?,?,?)",
                [
                    (version, *v, r["system"], r["id"])
                    for r in records
                    for v in r["vehicles"]
                ],
            )
        activate(db, source, version)
    return bool(new)


def activate(db, source, version):
    db.execute(
        """INSERT INTO corpus_active VALUES(?,?,NULL) ON CONFLICT(source) DO UPDATE
        SET previous=version,version=excluded.version WHERE version<>excluded.version""",
        (source, version),
    )


def rollback(db, source):
    with db:
        row = db.execute(
            "SELECT previous FROM corpus_active WHERE source=?", (source,)
        ).fetchone()
        if not row or not row[0]:
            raise ValueError("No earlier version to restore")
        activate(db, source, row[0])


def find_recalls(db, make, model, year, system=None):
    """Exact model match: an Elantra GT recall is not an Elantra recall."""
    rows = db.execute(
        """SELECT DISTINCT r.id,r.record FROM corpus_active a
        JOIN recall_vehicles v ON v.version=a.version
        JOIN recalls r ON r.version=v.version AND r.id=v.id
        WHERE v.make=? AND v.model=? AND v.year=? AND (? IS NULL OR v.system=?)
        ORDER BY r.id DESC""",
        (make.upper(), model.upper(), year, system, system),
    ).fetchall()
    return [json.loads(row[1]) for row in rows]
