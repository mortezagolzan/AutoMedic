"""One parameterized statement for both the test fixture and the D1 HTTP API."""

import os
import re
from uuid import UUID

import httpx

from services.common import Evidence, Query, database, trace

SQL = """
 SELECT record FROM evidence JOIN evidence_fts ON evidence.id=evidence_fts.id
 WHERE evidence_fts MATCH ? AND json_extract(record,'$.vehicle.year')=CAST(? AS INTEGER)
 AND json_extract(record,'$.vehicle.make')=? AND json_extract(record,'$.vehicle.model')=?
 AND (?='' OR json_extract(record,'$.vehicle.engine')=?)
 AND (?='' OR ? IN (SELECT value FROM json_each(record,'$.vehicle.platforms')))
 LIMIT 1
"""
mode = os.environ.get("EVIDENCE_MODE", "fixture")
db = database("knowledge") if mode == "fixture" else None


async def remote(params):
    account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    database_id = UUID(os.environ["CLOUDFLARE_D1_DATABASE_ID"])
    if not re.fullmatch("[a-f0-9]{32}", account):
        raise ValueError("Invalid account")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{database_id}/query"
    headers = {"Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"]}
    async with httpx.AsyncClient(timeout=3, trust_env=False) as http:
        response = await http.post(
            url, headers=headers, json={"sql": SQL, "params": params}
        )
        payload = response.raise_for_status().json()
    if not payload["success"] or not payload["result"][0]["success"]:
        raise ValueError("D1 query failed")
    trace("D1", "ok")
    rows = payload["result"][0]["results"]
    return rows[0] if rows else None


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
    if mode == "d1":
        row = await remote(params)
    elif mode == "fixture":
        row = db.execute(SQL, params).fetchone()
    else:
        raise ValueError("Unknown evidence mode")
    return Evidence.model_validate_json(row["record"]) if row else None
