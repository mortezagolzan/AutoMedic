"""The public map listings: which shops are close to a place, and where a shop is."""

import json
import math
from zoneinfo import ZoneInfo

from services.common import CALENDAR, CITIES, MOST_SHOPS, ROOT, Shop
from services.policy import plain, town

FILE = json.loads((ROOT / "data/shops.json").read_text())
LISTED = {s["id"]: s for s in FILE["shops"]}
# How far a shop may be from the city centre or from the driver, in kilometres.
REACH = 12
# Sharing a location helps only in the city the driver asks about.
SAME_CITY = 40


def distance(a, b):
    """Straight line, in kilometres."""
    (lat, lon), (there, here) = a, b
    x = math.radians(here - lon) * math.cos(math.radians((lat + there) / 2))
    return 6371 * math.hypot(math.radians(there - lat), x)


def spot(item):
    return item["lat"], item["lon"]


def closest(point, reach=REACH, most=MOST_SHOPS):
    """The closest shops, each name once."""
    found = {}
    for listing in FILE["shops"]:
        km = round(distance(point, spot(listing)), 1)
        if km <= reach:
            rest = {k: v for k, v in listing.items() if k not in ("lat", "lon")}
            shop = Shop(**rest, km=km)
            same = found.setdefault(shop.name.lower(), shop)
            if km < same.km:
                found[shop.name.lower()] = shop
    return sorted(found.values(), key=lambda s: (s.km, s.id))[:most]


def around(place):
    """The city's full name, where distances start, that point, and the closest shops."""
    listed = town(place.city)
    if not listed:
        return place.city, "centre", None, []
    name = f"{listed['name']}, {listed['province']}"
    driver = place.near and (place.near.lat, place.near.lon)
    near = driver and distance(driver, spot(listed)) <= SAME_CITY
    if near and (shops := closest(driver)):
        return name, "driver", driver, shops
    # Nothing close by, or no location: the city centre is the better start.
    return name, "centre", spot(listed), closest(spot(listed))


def called(name, point):
    """The closest shop with this name in the area, however the driver wrote it."""
    wanted = plain(name)
    if len(wanted) < 3 or not point:
        return None
    for shop in closest(point, SAME_CITY, None):
        words = plain(shop.name)
        if f" {wanted} " in f" {words} " or f" {words} " in f" {wanted} ":
            return shop
    return None


def home(shop_id):
    """The city closest to a shop, which gives its time zone."""
    here = spot(LISTED[shop_id])
    return min(CITIES, key=lambda city: distance(here, spot(city)))


def zone(city):
    return ZoneInfo(CALENDAR["zones"][city["province"]])
