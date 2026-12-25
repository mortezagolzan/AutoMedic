"""Parameterized lookup against the fixture or the VM's read-only database."""

import os
from pathlib import Path

from services.common import Evidence, Query, database
from services.storage import open_evidence

SQL = """
 SELECT record FROM evidence JOIN evidence_fts ON evidence.id=evidence_fts.id
 WHERE evidence_fts MATCH ? AND json_extract(record,'$.vehicle.year')=CAST(? AS INTEGER)
 AND json_extract(record,'$.vehicle.make')=? AND json_extract(record,'$.vehicle.model')=?
 AND (?='' OR json_extract(record,'$.vehicle.engine')=?)
 AND (?='' OR ? IN (SELECT value FROM json_each(record,'$.vehicle.platforms')))
 LIMIT 1
"""
path = os.environ.get("EVIDENCE_DB")
db = open_evidence(Path(path)) if path is not None else database("knowledge")


async def search(vehicle: Query):
    engine = vehicle.engine or ""
    platform = vehicle.platform or ""
    params = [
        '"' + vehicle.code + '"',
        str(vehicle.year),
        vehicle.make,
        vehicle.model,
        engine,
        engine,
        platform,
        platform,
    ]
    row = db.execute(SQL, params).fetchone()
    return Evidence.model_validate_json(row["record"]) if row else None
