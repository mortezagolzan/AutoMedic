"""Parameterized lookup against the fixture or read-only SQLite or D1."""

import os
from pathlib import Path

from services.common import Evidence, Query, database
from services.storage import open_evidence
from services.store import Store

path = os.environ.get("EVIDENCE_DB")
db = (
    open_evidence(Path(path))
    if path is not None
    else (None if os.getenv("D1_GATEWAY_URL") else database("knowledge"))
)
store = Store("knowledge", db)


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
    row = await store.run("search", *params)
    return Evidence.model_validate_json(row["record"]) if row else None
