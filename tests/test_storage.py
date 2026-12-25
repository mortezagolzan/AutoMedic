import sqlite3
from contextlib import closing

import pytest

from services.storage import build, open_evidence


def test_existing_volume_is_read_only_and_never_reseeded(tmp_path):
    path = tmp_path / "knowledge.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        open_evidence(path)
    build(path)
    with closing(open_evidence(path)) as db, pytest.raises(sqlite3.OperationalError):
        db.execute("DELETE FROM evidence")
    with pytest.raises(FileExistsError):
        build(path)


@pytest.mark.parametrize(
    "mutation",
    ["DELETE FROM evidence_fts", "UPDATE evidence SET record='{}'"],
)
def test_stale_evidence_stops_startup(tmp_path, mutation):
    path = tmp_path / "knowledge.sqlite"
    build(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(mutation)
    with pytest.raises(ValueError, match="Unexpected evidence"):
        open_evidence(path)
