"""Shared boundary types and process-local SQLite utilities."""

import json
import os
import secrets
import sqlite3
import ssl
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
TOOL = "search_technical_bulletins"
REVISION = "2025-11-25"
SKILL = "assess-bulletin"
SEED = json.loads((ROOT / "data/bulletin.json").read_text())
TTL = 1800
TLS = ssl.create_default_context()


def uid():
    return str(uuid4())


def database(name):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript((ROOT / "data" / f"{name}.sql").read_text())
    return db


def authorized(headers, key):
    secret = os.environ.get(key)
    return bool(
        secret
        and not headers.get("origin")
        and secrets.compare_digest(
            headers.get("authorization", "").encode(), f"Bearer {secret}".encode()
        )
    )


def trace(method, status, *, tool=None, evidence=None, resumed=None):
    path = os.environ.get("M1_TEST_TRACE")
    if path:
        event = {
            "method": method,
            "status": status,
            "tool": tool,
            "evidence": evidence,
            "resumed": resumed,
        }
        with open(path, "a") as stream:
            stream.write(
                json.dumps({k: v for k, v in event.items() if v is not None}) + "\n"
            )


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Facts(Strict):
    year: Annotated[int, Field(strict=True, ge=1900, le=2099)] | None = None
    make: Literal["Hyundai", "other"] | None = None
    model: Literal["Elantra", "other"] | None = None
    engine: Annotated[str, Field(pattern=r"^\d\.\d L$")] | None = None
    code: Annotated[str, Field(pattern=r"^[PBCU]\d{4}$")] | None = None
    platform: Literal["AD", "ADA", "other"] | None = None


class Query(Facts):
    year: Annotated[int, Field(strict=True, ge=1900, le=2099)]
    make: Literal["Hyundai"]
    model: Literal["Elantra"]
    code: Annotated[str, Field(pattern=r"^P\d{4}$")]


class Evidence(Strict):
    id: str
    kind: Literal["bulletin"]
    title: str
    url: str
    page: int
    issued: str
    observedAt: str
    market: Literal["US"]
    applicability: Literal["conditional"]
    summary: str
    vehicle: dict
    codes: list[str]
    limits: list[str]
    usage: str

    @model_validator(mode="after")
    def reviewed_only(self):
        if self.model_dump() != SEED:
            raise ValueError("Unreviewed evidence")
        return self


class Results(Strict):
    bulletins: list[Evidence] = Field(max_length=1)


class Claim(Strict):
    description: str
    sourceIds: list[str] = Field(min_length=1)


class Finding(Strict):
    possibleCauses: list[Claim]
    unknowns: list[str]
    mechanicQuestion: str
    componentIds: list[str]
    sources: list[Evidence] = Field(max_length=1)

    @model_validator(mode="after")
    def citations(self):
        if {s for c in self.possibleCauses for s in c.sourceIds} != {
            r.id for r in self.sources
        }:
            raise ValueError("Citation mismatch")
        return self


class Turn(Strict):
    turnId: UUID
    text: str = Field(min_length=1, max_length=1000)
    locale: Literal["en-CA"]
    city: str | None = Field(default=None, max_length=80)


class Text(Strict):
    type: Literal["text", "question"] = "text"
    text: str


class Source(Strict):
    type: Literal["source"] = "source"
    source: Evidence


class Answer(Strict):
    turnId: UUID
    traceId: UUID = Field(default_factory=uuid4)
    status: Literal["completed", "partial", "needs_input", "unavailable"]
    urgency: Literal["urgent", "unknown"] = "unknown"
    blocks: list[Text | Source] = Field(min_length=1)
    taskId: UUID | None = None
