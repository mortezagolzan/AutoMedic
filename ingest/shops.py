"""Build data/shops.json: car repair shops in a few Canadian cities, from OpenStreetMap."""

import json
import math
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

API = "https://overpass-api.de/api/interpreter"
# City, province, other names, and the centre that distances are measured from.
CITIES = [
    ("St. John's", "NL", ["st johns", "saint johns"], 47.5615, -52.7126),
    ("Halifax", "NS", ["dartmouth"], 44.6488, -63.5752),
    ("Moncton", "NB", [], 46.0878, -64.7782),
    ("Québec City", "QC", ["quebec city", "quebec"], 46.8139, -71.2080),
    ("Montréal", "QC", ["montreal"], 45.5019, -73.5674),
    ("Ottawa", "ON", [], 45.4215, -75.6972),
    ("Toronto", "ON", ["gta"], 43.6532, -79.3832),
    ("Mississauga", "ON", [], 43.5890, -79.6441),
    ("Hamilton", "ON", [], 43.2557, -79.8711),
    ("London", "ON", [], 42.9849, -81.2453),
    ("Winnipeg", "MB", [], 49.8954, -97.1385),
    ("Regina", "SK", [], 50.4452, -104.6189),
    ("Saskatoon", "SK", [], 52.1332, -106.6700),
    ("Calgary", "AB", [], 51.0447, -114.0719),
    ("Edmonton", "AB", [], 53.5461, -113.4938),
    ("Vancouver", "BC", [], 49.2827, -123.1207),
    ("Victoria", "BC", [], 48.4284, -123.3656),
]
RADIUS = 12_000
# The map tags these as car repair too, but they do not fix brakes or engines.
OTHER = re.compile(
    r"glass|collision|body|carross|detail|esth[eé]ti|upholster|\btint|vitre|audio|wash|\brust",
    re.IGNORECASE,
)
MOST = 12


def distance(lat, lon, there, here):
    """Straight line, in kilometres."""
    x = math.radians(here - lon) * math.cos(math.radians((lat + there) / 2))
    return round(6371 * math.hypot(math.radians(there - lat), x), 1)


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


def shop(item, lat, lon):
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
        "km": distance(lat, lon, at["lat"], at["lon"]),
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


def choose(items, lat, lon):
    """The closest listings with a way to contact them, each name once."""
    found = sorted(
        filter(None, (shop(i, lat, lon) for i in items)),
        key=lambda s: (s["km"], s["id"]),
    )
    first = {}
    for listing in found:
        first.setdefault(listing["name"].lower(), listing)
    return list(first.values())[:MOST]


def main(target):
    cities, dated = [], None
    with httpx.Client(timeout=90, headers={"User-Agent": "shop-list-import/1"}) as web:
        for name, province, also, lat, lon in CITIES:
            query = (
                f'[out:json][timeout:60];nwr["shop"="car_repair"]["name"]'
                f"(around:{RADIUS},{lat},{lon});out tags center;"
            )
            for wait in (10, 30, 60, None):
                try:
                    reply = web.post(API, data={"data": query})
                    if reply.status_code not in (429, 504) or not wait:
                        break
                except httpx.TransportError:
                    if not wait:
                        raise
                time.sleep(wait)
            data = reply.raise_for_status().json()
            dated = data["osm3s"]["timestamp_osm_base"][:10]
            shops = choose(data["elements"], lat, lon)
            print(f"{name}: {len(shops)} of {len(data['elements'])}", file=sys.stderr)
            cities.append(
                {"name": name, "province": province, "also": also, "shops": shops}
            )
            time.sleep(2)
    Path(target).write_text(
        json.dumps(
            {
                "source": "OpenStreetMap",
                "licence": "ODbL 1.0",
                "attribution": "© OpenStreetMap contributors",
                "url": "https://www.openstreetmap.org/copyright",
                "dataDate": dated or datetime.now(UTC).date().isoformat(),
                "cities": cities,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
