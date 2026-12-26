"""Turn the Transport Canada recall file into a small, reproducible snapshot.

Run `python -m ingest.recalls --out DIR` to download the file, or add `--source FILE`.
"""

import argparse
import csv
import hashlib
import html
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "transport-canada-recalls"
SPEC = json.loads((ROOT / "data/sources.json").read_text())[SOURCE]
PAGE = "https://wwwapps.tc.gc.ca/Saf-Sec-Sur/7/VRDB-BDRV/search-recherche/detail.aspx?lang=eng&rn="
MAKES = ROOT / "data/makes.json"
CATEGORIES = {"Car", "SUV", "Light Truck & Van", "Minivan"}
FIRST_YEAR = 2008
IGNITION = re.compile(r"ignition coil|spark plug|misfir", re.IGNORECASE)
REPLACED = re.compile(
    r"(?:replaced|superseded) by (?:Transport Canada )?Recall"
    r"\s*(?:No\.?|#|number)?\s*:?\s*#?(\d{4})\s*-?\s*(\d{3})\b",
    re.IGNORECASE,
)
# The file treats this one Land Rover model as a make of its own.
RENAMED = {("RANGE ROVER", "EVOQUE"): ("LAND ROVER", "RANGE ROVER EVOQUE")}
FIELDS = {
    "number": "RECALL_NUMBER_NUM",
    "year": "YEAR",
    "category": "CATEGORY_ETXT",
    "make": "MAKE_NAME_NM",
    "model": "MODEL_NAME_NM",
    "system": "SYSTEM_TYPE_ETXT",
    "type": "NOTIFICATION_TYPE_ETXT",
    "text": "COMMENT_ETXT",
    "date": "RECALL_DATE_DTE",
}


def plain(value):
    """Source text can hold markup. Keep the words only."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def version(records):
    return hashlib.sha256(canonical(records).encode()).hexdigest()


def parse(row):
    """Return a clean row, or the reason it cannot be used."""
    value = {k: (row[column] or "").strip() for k, column in FIELDS.items()}
    if not re.fullmatch(r"\d{7}", value["number"]):
        return None, "invalid recall number"
    year = re.fullmatch(r"(\d{4})(?:\.0)?", value["year"])
    if not year or not 1900 <= int(year[1]) <= 2099:
        return None, "invalid model year"
    try:
        date.fromisoformat(value["date"])
    except ValueError:
        return None, "invalid date"
    value["text"] = plain(value["text"])
    if not all(value.values()):
        return None, "missing field"
    value["year"] = int(year[1])
    value["make"] = " ".join(value["make"].upper().split())
    # The file spells "TOWN & COUNTRY" both ways.
    value["model"] = " ".join(value["model"].upper().split()).replace(" AND ", " & ")
    car = value["make"], value["model"]
    value["make"], value["model"] = RENAMED.get(car, car)
    return value, None


def system(row):
    if row["system"] == "Brakes":
        return "brakes"
    return "ignition" if IGNITION.search(row["text"]) else None


def normalize(rows):
    """Group rows into recalls. Every input row is counted exactly once."""
    counts, rejected = Counter(), Counter()
    groups, vehicles, seen = {}, defaultdict(set), set()
    for raw in rows:
        counts["read"] += 1
        row, reason = parse(raw)
        if reason:
            counts["rejected"] += 1
            rejected[reason] += 1
            continue
        if row["category"] not in CATEGORIES or row["year"] < FIRST_YEAR:
            counts["outOfScope"] += 1
            continue
        number, vehicle = row["number"], (row["make"], row["model"], row["year"])
        shared = {k: row[k] for k in ("system", "type", "text", "date")}
        if groups.setdefault(number, shared) != shared:
            counts["rejected"] += 1
            rejected["conflicts with an earlier row"] += 1
            continue
        if (number, vehicle) in seen:
            counts["duplicate"] += 1
            continue
        seen.add((number, vehicle))
        vehicles[number].add(vehicle)

    chosen = {n: s for n, row in groups.items() if (s := system(row))}
    replaced = {}
    for number in list(chosen):
        match = REPLACED.search(groups[number]["text"])
        target = "".join(match.groups()) if match else None
        if groups[number]["type"] == "Superseded" and target in groups:
            replaced[number] = target
            # Keep the replacement even if it is filed under another system.
            chosen.setdefault(target, chosen[number])

    records = []
    for number, name in sorted(chosen.items()):
        # A replacement may cover only some vehicles. Never hide the others.
        covered = vehicles[replaced[number]] if number in replaced else set()
        current = sorted(vehicles[number] - covered)
        counts["replacedVehicles"] += len(vehicles[number] & covered)
        if not current:
            counts["replacedRecalls"] += 1
            continue
        row = groups[number]
        records.append(
            {
                "id": "TC-" + number,
                "kind": "recall",
                "number": f"{number[:4]}-{number[4:]}",
                "market": "CA",
                "issued": row["date"],
                "system": name,
                "sourceSystem": row["system"],
                "notification": row["type"],
                "text": row["text"],
                "url": PAGE + number,
                "vehicles": [list(v) for v in current],
            }
        )
    kept = sum(len(vehicles[n]) for n in chosen)
    counts["outOfScope"] += len(seen) - kept
    counts["accepted"] = kept - counts["replacedVehicles"]
    counts["recalls"] = len(records)
    total = sum(
        counts[k]
        for k in (
            "rejected",
            "outOfScope",
            "duplicate",
            "accepted",
            "replacedVehicles",
        )
    )
    if total != counts["read"]:
        raise ValueError("Row counts do not balance")
    return records, dict(counts), dict(rejected)


def coverage(records):
    table = {}
    for name in ("brakes", "ignition"):
        found = [r for r in records if r["system"] == name]
        cars = [v for r in found for v in r["vehicles"]]
        table[name] = {
            "recalls": len(found),
            "vehicles": len(set(map(tuple, cars))),
            "makes": len({v[0] for v in cars}),
            "years": [min(v[2] for v in cars), max(v[2] for v in cars)]
            if cars
            else None,
        }
    return table


def names(rows):
    """Every car the file mentions and its years, including cars with no recall in scope."""
    known = {m["name"].upper() for m in json.loads(MAKES.read_text())}
    found = defaultdict(lambda: defaultdict(set))
    for raw in rows:
        row, _ = parse(raw)
        if (
            row
            and row["category"] in CATEGORIES
            and row["year"] >= FIRST_YEAR
            and row["make"] in known
            and "ADAPTER" not in row["model"]
            and row["model"] != "GL1800"  # A motorcycle filed as a car.
        ):
            found[row["make"]][row["model"]].add(row["year"])
    return {
        make: {model: sorted(years) for model, years in sorted(models.items())}
        for make, models in sorted(found.items())
    }


def write_names(path, out):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        table = names(csv.DictReader(stream))
    lines = [
        f"{json.dumps(make)}: {json.dumps(models, ensure_ascii=False)}"
        for make, models in table.items()
    ]
    out.write_text("{\n" + ",\n".join(lines) + "\n}\n")


def snapshot(path, retrieved=None, revision=None):
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if missing := set(FIELDS.values()) - set(reader.fieldnames or []):
            raise ValueError(f"Source columns changed: {sorted(missing)}")
        records, counts, rejected = normalize(reader)
    if not records:
        raise ValueError("No usable recalls")
    manifest = {
        "source": SOURCE,
        # The version depends on content only, so the same data gives the same version.
        "version": version(records),
        "sha256": checksum,
        "retrievedAt": retrieved,
        "sourceRevision": revision,
        **{k: v for k, v in SPEC.items() if k != "maxBytes"},
        "scope": {"categories": sorted(CATEGORIES), "modelYearsFrom": FIRST_YEAR},
        "counts": counts,
        "rejected": rejected,
        "coverage": coverage(records),
    }
    return {"manifest": manifest, "records": records}


def download(path):
    """Fetch only the approved address and stop at the size limit."""
    size = 0
    with (
        httpx.stream("GET", SPEC["url"], timeout=60, trust_env=False) as response,
        path.open("wb") as out,
    ):
        if response.status_code != 200:
            raise RuntimeError(f"Source returned {response.status_code}")
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > SPEC["maxBytes"]:
                raise RuntimeError("Source is larger than expected")
            out.write(chunk)
        revision = response.headers.get("last-modified")
    return datetime.now(UTC).isoformat(timespec="seconds"), revision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    path, details = args.source, (None, None)
    if path is None:
        path = args.out / "source.csv"
        details = download(path)
    result = snapshot(path, *details)
    (args.out / "recalls.json").write_text(canonical(result))
    write_names(path, args.out / "vehicles.json")
    (args.out / "manifest.json").write_text(
        json.dumps(result["manifest"], indent=2, ensure_ascii=False) + "\n"
    )
    print(
        json.dumps(
            {
                k: result["manifest"][k]
                for k in ("version", "counts", "rejected", "coverage")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
