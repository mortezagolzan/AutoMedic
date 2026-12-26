"""Real Transport Canada rows (French text removed) plus deliberately broken ones."""

import copy
import csv
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ingest import recalls
from ingest.corpus import find_recalls, load, prepare, rollback

FIXTURE = Path(__file__).parent / "fixtures/recalls.csv"


def rows():
    with FIXTURE.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture
def snapshot():
    return recalls.snapshot(FIXTURE)


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as connection:
        prepare(connection)
        yield connection


def numbers(found):
    return [r["number"] for r in found]


def test_A07_repeated_import_is_stable(db, snapshot):
    def state():
        return [
            db.execute(f"SELECT * FROM {t} ORDER BY 1,2").fetchall()
            for t in ("recalls", "recall_vehicles", "corpus_versions", "corpus_active")
        ]

    assert load(db, snapshot)
    first = state()
    assert not load(db, recalls.snapshot(FIXTURE))
    assert state() == first
    (recall,) = find_recalls(db, "Hyundai", "Elantra", 2017)
    assert recall["number"] == "2017-055"
    assert recall["vehicles"] == [["HYUNDAI", "ELANTRA", 2017]]
    assert recall["market"] == "CA"
    assert recall["url"].endswith("rn=2017055")


def test_row_order_and_repeats_do_not_change_the_version(snapshot):
    records, counts, _ = recalls.normalize(list(reversed(rows())) + rows())
    assert records == snapshot["records"]
    assert counts["duplicate"] > snapshot["manifest"]["counts"]["duplicate"]


def test_similar_model_names_stay_separate(db, snapshot):
    load(db, snapshot)
    assert numbers(find_recalls(db, "Hyundai", "Elantra GT", 2017)) == [
        "2023-125",
        "2022-244",
    ]
    assert find_recalls(db, "Hyundai", "Elantra", 2016) == []
    assert find_recalls(db, "Hyundai", "Elantra", 2017, "ignition") == []


def test_replaced_recall_is_hidden_only_for_covered_vehicles(snapshot):
    found = {r["number"]: r for r in snapshot["records"]}
    # Kia 2020-405 was replaced for every vehicle.
    assert "2020-405" not in found
    assert "2021-278" in found
    # Ford 2021-727 was replaced for one of its two vehicles.
    old = {tuple(v) for v in found["2021-727"]["vehicles"]}
    new = {tuple(v) for v in found["2025-553"]["vehicles"]}
    assert old and not old & new


def test_replacement_missing_from_the_source_keeps_the_old_recall():
    kept = [r for r in rows() if r["RECALL_NUMBER_NUM"] != "2021278"]
    assert "2020-405" in numbers(recalls.normalize(kept)[0])


def test_unusable_rows_are_counted_by_reason():
    base = next(r for r in rows() if r["RECALL_NUMBER_NUM"] == "2017055")
    broken = [
        base | {"YEAR": "-9999.0"},
        base | {"RECALL_NUMBER_NUM": "197801T"},
        base | {"RECALL_DATE_DTE": "soon"},
        base | {"COMMENT_ETXT": "<p> </p>"},
        base | {"MODEL_NAME_NM": "ACCENT", "COMMENT_ETXT": "Different text"},
    ]
    records, counts, rejected = recalls.normalize([base, *broken])
    assert numbers(records) == ["2017-055"]
    assert counts["rejected"] == sum(rejected.values()) == 5
    assert rejected == {
        "invalid model year": 1,
        "invalid recall number": 1,
        "invalid date": 1,
        "missing field": 1,
        "conflicts with an earlier row": 1,
    }


def test_coverage_matches_the_records(snapshot):
    brakes = [r for r in snapshot["records"] if r["system"] == "brakes"]
    table = snapshot["manifest"]["coverage"]
    assert table["brakes"]["recalls"] == len(brakes)
    assert table["brakes"]["vehicles"] == len(
        {tuple(v) for r in brakes for v in r["vehicles"]}
    )
    assert table["ignition"] == {
        "recalls": 0,
        "vehicles": 0,
        "makes": 0,
        "years": None,
    }


def test_markup_is_removed():
    text = 'Replaced <a href="https://example.org">here</a> &amp; there\n now'
    assert recalls.plain(text) == "Replaced here & there now"


def test_changed_columns_stop_the_import(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text(FIXTURE.read_text().replace("MODEL_NAME_NM", "MODEL", 1))
    with pytest.raises(ValueError, match="columns changed"):
        recalls.snapshot(path)


def test_rollback_restores_the_previous_version(db, snapshot):
    load(db, snapshot)
    with pytest.raises(ValueError, match="No earlier version"):
        rollback(db, recalls.SOURCE)
    kept = [r for r in snapshot["records"] if r["number"] != "2017-055"]
    newer = {"manifest": dict(snapshot["manifest"]), "records": kept}
    newer["manifest"]["version"] = recalls.version(kept)
    load(db, newer)
    assert find_recalls(db, "Hyundai", "Elantra", 2017) == []
    rollback(db, recalls.SOURCE)
    assert numbers(find_recalls(db, "Hyundai", "Elantra", 2017)) == ["2017-055"]


def test_altered_snapshot_is_refused(db, snapshot):
    altered = copy.deepcopy(snapshot)
    altered["records"][0]["text"] = "Changed"
    with pytest.raises(ValueError, match="does not match"):
        load(db, altered)
    assert db.execute("SELECT count(*) FROM recalls").fetchone() == (0,)
