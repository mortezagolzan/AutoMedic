"""Parameterized lookup against the fixture or read-only SQLite or D1."""

import json
import os
from pathlib import Path

from services.common import Evidence, Query, Recall, RecallQuery, RecallResults
from services.storage import memory, open_evidence
from services.store import Store
from services.vehicles import vin_check

path = os.environ.get("EVIDENCE_DB")
db = (
    open_evidence(Path(path))
    if path is not None
    else (None if os.getenv("D1_GATEWAY_URL") else memory())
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


async def recalls(vehicle: RecallQuery):
    system = vehicle.system or ""
    row = await store.run(
        "recalls",
        vehicle.make.upper(),
        vehicle.model.upper(),
        vehicle.year,
        system,
        system,
    )
    if not row:
        raise ValueError("Recall data is not loaded")
    fields = ("id", "number", "issued", "system", "text", "url")
    return RecallResults(
        dataDate=row["retrieved"][:10],
        recalls=[
            Recall(
                **{k: r[k] for k in fields},
                component=r["sourceSystem"],
                year=vehicle.year,
                make=vehicle.make,
                model=vehicle.model,
                vinCheckUrl=vin_check(vehicle.make),
            )
            for r in json.loads(row["records"])
        ],
    )
