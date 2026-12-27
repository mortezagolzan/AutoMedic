"""Assemble the single-module Worker and additive D1 migration in Actions."""

import json
from pathlib import Path

from services.queries import QUERIES

root = Path("infra/render")
dist = root / "dist"
dist.mkdir(exist_ok=True)
(dist / "worker.js").write_text(
    "const QUERIES=" + json.dumps(QUERIES) + ";\n" + (root / "gateway.js").read_text()
)
(dist / "migration.sql").write_text(
    Path("data/coordinator.sql")
    .read_text()
    .split("CREATE TABLE IF NOT EXISTS budget_counters")[0]
    + Path("data/diagnosis.sql").read_text()
    + Path("data/bookings.sql").read_text()
    + (root / "session.sql").read_text()
)
