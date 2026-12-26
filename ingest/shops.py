"""Build data/shops.json: car repair shops around Canadian cities, from OpenStreetMap."""

import json
import math
import re
import sys
import time
from pathlib import Path

import httpx

# Free public servers. The second is asked only if the first one is busy.
SERVERS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
# Written by hand. The app and the page read it too.
CITIES = json.loads((Path(__file__).parents[1] / "data/cities.json").read_text())
# Kilometres from the centre to each side of the square we ask for.
REACH = 20
ROUNDS = 6
# The map tags these as car repair too, but they do not fix brakes or engines.
OTHER = re.compile(
    r"glass|collision|body|carross|detail|esth[eé]ti|upholster|\btint|vitre|audio|wash|\brust",
    re.IGNORECASE,
)


def phone(text):
    digits = re.sub(r"\D", "", (text or "").split(";")[0]).removeprefix("1")
    if not re.fullmatch(r"[2-9]\d{2}[2-9]\d{6}", digits):
        return None
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"


def website(text):
    text = (text or "").split(";")[0].strip()
    text = text if "://" in text else "https://" + text
    good = re.fullmatch(
        r"https?://[a-z0-9.-]+\.[a-z]{2,}(?:[/?][^\s\"<>]*)?", text, re.I
    )
    return text if good and len(text) <= 200 else None


def shop(item):
    """One listing, or None if a driver could not reach or find it."""
    tags, at = item["tags"], item.get("center") or item
    name = " ".join(tags.get("name", "").split())
    street = " ".join(
        filter(None, (tags.get("addr:housenumber"), tags.get("addr:street")))
    )
    found = {
        "id": f"{item['type']}/{item['id']}",
        "name": name,
        "address": street if tags.get("addr:street") else None,
        "phone": phone(tags.get("phone") or tags.get("contact:phone")),
        "website": website(tags.get("website") or tags.get("contact:website")),
        "lat": round(at["lat"], 4),
        "lon": round(at["lon"], 4),
    }
    closed = any(k.startswith(("disused", "abandoned")) for k in tags)
    if (
        not 2 <= len(name) <= 80
        or closed
        or OTHER.search(name)
        or not (found["phone"] or found["website"])
    ):
        return None
    return {k: v for k, v in found.items() if v is not None}


def build(items, dated):
    """The file's text, with one shop on each line so that changes are easy to read."""
    found = {s["id"]: s for s in filter(None, map(shop, items))}
    head = {
        "source": "OpenStreetMap",
        "licence": "ODbL 1.0",
        "attribution": "© OpenStreetMap contributors",
        "url": "https://www.openstreetmap.org/copyright",
        "dataDate": dated,
    }
    lines = [json.dumps(found[i], ensure_ascii=False) for i in sorted(found)]
    start = json.dumps(head, ensure_ascii=False, indent=2).removesuffix("\n}")
    return start + ',\n  "shops": [\n    ' + ",\n    ".join(lines) + "\n  ]\n}\n"


def fetch(web, city):
    """The city's listings, or None if both servers are busy."""
    lat, lon = city["lat"], city["lon"]
    up, across = REACH / 111.2, REACH / (111.2 * math.cos(math.radians(lat)))
    # A square is much less work for the server than a circle.
    square = f"{lat - up:.4f},{lon - across:.4f},{lat + up:.4f},{lon + across:.4f}"
    query = (
        f'[out:json][timeout:60];nwr["shop"="car_repair"]["name"]({square});'
        "out tags center;"
    )
    for server in SERVERS:
        try:
            reply = web.post(server, data={"data": query})
            # A remark means that the server stopped before it was done.
            if reply.status_code == 200 and "remark" not in reply.json():
                return reply.json()
        except httpx.TransportError:
            pass
    return None


def main(target):
    """Go back for the cities that failed. Write nothing until every city is there."""
    found = {}
    with httpx.Client(timeout=75, headers={"User-Agent": "shop-list-import/1"}) as web:
        for _ in range(ROUNDS):
            for city in CITIES:
                if city["name"] in found:
                    continue
                if data := fetch(web, city):
                    found[city["name"]] = data
                count = len(data["elements"]) if data else "busy"
                print(f"{city['name']}: {count}", file=sys.stderr, flush=True)
                time.sleep(15)
    if len(found) < len(CITIES):
        raise SystemExit("The map servers are busy. Try again later.")
    items = [item for data in found.values() for item in data["elements"]]
    dated = min(d["osm3s"]["timestamp_osm_base"][:10] for d in found.values())
    Path(target).write_text(build(items, dated))


if __name__ == "__main__":
    main(sys.argv[1])
