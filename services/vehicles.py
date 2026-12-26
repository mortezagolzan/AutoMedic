"""Recognize a car in plain English, using the names in Transport Canada's file.

Similar names are never merged: an Elantra GT is not an Elantra. When a name could be
two cars, or an ordinary word, the make or model stays empty so the chat can ask.
"""

import json
import re
import unicodedata
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
MAKES = {m["name"].upper(): m for m in json.loads((DATA / "makes.json").read_text())}
YEARS = json.loads((DATA / "vehicles.json").read_text())

# These names are also everyday words, so they need a make or year beside them.
EVERYDAY = """ACCENT AIR ARMADA ARTURA ASCENT ASPEN ASTRA ATLAS AURA AVENGER BEETLE BLAZER BOLT BRONCO
    CALIBER CALIFORNIA CAPRICE CHALLENGER CHARGER CLARITY CLUBMAN COBALT COLORADO COMMANDER
    COMPASS CONTINENTAL CONVERTIBLE CORSAIR COUPE CROWN CUBE DAKOTA DART DAWN DEFENDER DISCOVERY
    ECLIPSE EDGE ELEMENT ENCLAVE ENCORE ENDEAVOR ENVOY EQUATOR ESCAPE EXPEDITION EXPLORER
    EXPRESS FIT FLEX FOCUS FORTE FRONTIER FUSION GENESIS GHOST GLADIATOR GOLF GRAVITY HORNET
    INSIGHT JOURNEY KARMA KICKS LEAF LEGACY LIBERTY MAGNUM MATRIX MAVERICK
    MILAN MIRAGE MONTANA NAUTILUS NAVIGATOR NITRO OCEAN OPTIMA OUTBACK OUTLOOK PASSPORT
    PATRIOT PHANTOM PILOT PROLOGUE QUEST RABBIT RANGER RAPIDE REGAL RENEGADE ROADSTER
    ROGUE ROMA SKY SOLSTICE SONIC SOUL SPARK SPECTRE STINGER SWIFT TAXI TITAN
    TRANSIT TRAVERSE TRIBUTE VANTAGE VENUE VERSA VIBE VIPER VOLT VOYAGER WAVE WRAITH ZEPHYR
    I3 I4 I5 I7 I8 P1 F12"""
WORDS = set(EVERYDAY.split())
LOOSE_MAKES = {"MINI", "SMART", "MERCURY", "SATURN", "LOTUS", "GENESIS"}
CODES = (
    "AMG ATS CLA CLE DBS ELR EQB EQE EQS ESV EUV EXT GLA GLE GTI ILX LFA PHEV RAV SUV"
)
UPPER = set(CODES.split())
YEAR = r"(?:19|20)\d\d"


def plain(text):
    folded = unicodedata.normalize("NFKD", text)
    return "".join(c for c in folded if not unicodedata.combining(c)).upper()


def key(name):
    """F-150, F 150 and F150 are the same name."""
    return re.sub(r"[^A-Z0-9]", "", re.sub(r"\bAND\b", "", plain(name)))


def pattern(name):
    parts = re.findall(r"[A-Z]+|\d+|[^A-Z\d]+", plain(name))
    result = ""
    for i, part in enumerate(parts):
        if part.isalnum():
            if i and parts[i - 1].isalnum():
                result += r"[\s.-]?"
            result += part
        elif "&" in part:
            result += r"\s*(?:&|\bAND\b)\s*"
        elif 0 < i < len(parts) - 1:
            words = parts[i - 1][-1].isalpha() == parts[i + 1][0].isalpha()
            result += r"[\s-]+" if part.isspace() and words else r"[\s.-]*"
    return result


def either(names):
    return re.compile(
        r"(?<![A-Z0-9])(?:"
        + "|".join(pattern(n) for n in sorted(names, key=len, reverse=True))
        + r")(?![A-Z0-9])"
    )


MODELS = {}
for make, models in YEARS.items():
    for model in sorted(models, key=len):
        MODELS.setdefault(key(model), {}).setdefault(make, model)
SPOKEN = {
    key(name): make
    for make, m in MAKES.items()
    for name in (make, *m.get("aliases", []))
}
FIND_MODEL = either({m for models in YEARS.values() for m in models})
FIND_MAKE = either([n for m in MAKES for n in (m, *MAKES[m].get("aliases", []))])

# Real words one letter away from a car name.
ORDINARY = {
    "BOLSTER",
    "BOOSTER",
    "BRICK",
    "BUCK",
    "CANCER",
    "CARRY",
    "CIVIL",
    "COOLER",
    "COPPER",
    "CRUDE",
    "ELITE",
    "ELSE",
    "HAMMER",
    "MAXIM",
    "SENTRY",
    "SUMMER",
}
# Names distinct enough to recognize from a small typing mistake.
DISTINCT = sorted(
    {
        n
        for n in {*MAKES, *(m for models in YEARS.values() for m in models)}
        if n.isalpha() and len(n) >= 5 and n not in WORDS | LOOSE_MAKES
    }
)

# Everyday names for models the file lists differently.
SAID = [
    (r"\b(?:MAZDA )?(?:MX-?5|MIATA)(?: MIATA)?\b", "MX-5 MIATA"),
    (r"\bGOLF GTI\b", "GTI"),
    (r"\b(?:MUSTANG )?MACH[ -]?E\b", "MUSTANG MACH-E"),
    (r"\b(?:RANGE ROVER )?(EVOQUE|VELAR)\b", r"RANGE ROVER \1"),
    (r"\bSUPER DUTY F[ -]?(\d50)\b", r"F-\1 SUPER DUTY"),
]
# Badges such as 330i or C300 only make sense once the make is known.
BADGES = {
    "BMW": [
        (r"\b([1-8])\d\d(?:XI|XD|CI|I|D|E)\b", r"\1 SERIES"),
        (r"\bM([2-8])\b", r"\1 SERIES"),
        (r"\b([1-8])-SERIES\b", r"\1 SERIES"),
    ],
    "MERCEDES-BENZ": [
        (
            r"\b(A|B|C|E|S|G|R|GL|ML|SL|CL|CLA|CLE|CLK|CLS|GLA|GLB|GLC|GLE|GLK|GLS|SLC|SLK)"
            r"(?:-CLASS|[ -]?\d{2,3}[DE]?)\b",
            r"\1 CLASS",
        )
    ],
}


def show(name):
    """HYUNDAI SANTA FE becomes Hyundai Santa Fe. Codes such as CR-V stay as they are."""
    if name in MAKES:
        return MAKES[name]["name"]

    def word(match):
        w = match[0]
        if w == "FE" or (len(w) > 2 and w not in UPPER and re.search("[AEIOUÉÁ]", w)):
            return w.capitalize()
        return w

    return re.sub(r"[^\W\d_]+", word, name)


def one_letter_apart(a, b):
    """True if one letter was changed, missed, added or swapped with its neighbour."""
    if len(a) > len(b):
        a, b = b, a
    start = next(
        (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), len(a)
    )
    x, y = a[start:], b[start:]
    if len(a) == len(b):
        return x[1:] == y[1:] or (x[:2] == y[:2][::-1] and x[2:] == y[2:])
    return x == y[1:]


def spelled(text):
    """Correct "civix 2012" to "CIVIC 2012", but only beside a year or a make."""
    parts = re.split(r"([^\W_]+)", text)
    words = parts[1::2]

    def near(word):
        word = plain(word)
        if len(word) < 4 or word in ORDINARY or FIND_MODEL.fullmatch(word):
            return None
        if FIND_MAKE.fullmatch(word):
            return None
        found = [n for n in DISTINCT if one_letter_apart(word, n)]
        return found[0] if len(found) == 1 else None

    def anchor(word):
        return re.fullmatch(YEAR, word) or key(word) in SPOKEN

    # Two passes, so a corrected make can support the model after it.
    for _ in range(2):
        for i, word in enumerate(words):
            beside = words[max(0, i - 1) : i] + words[i + 1 : i + 2]
            if any(map(anchor, beside)) and (fixed := near(word)):
                words[i] = fixed
    parts[1::2] = words
    return "".join(parts)


def known(make, model):
    return (model or "").upper() in YEARS.get((make or "").upper(), {})


def vin_check(make):
    return MAKES.get(make.upper(), {}).get("vinCheckUrl")


def makers(model, year=None):
    """Makes that sell this model, narrowed by year only when that settles it."""
    found = MODELS.get(key(model or ""), {})
    listed = [m for m in found if year in YEARS[m][found[m]]]
    return listed if len(listed) == 1 else list(found)


def models(make, year=None):
    """Models listed for this make, for a driver who does not know theirs."""
    return [
        show(model)
        for model, years in YEARS.get((make or "").upper(), {}).items()
        if not year or year in years
    ]


def related(make, model, year):
    """Other listings a driver could mean, such as F-250 Super Duty for an F-250."""

    def parts(name):
        return set(re.findall(r"[A-Z0-9]+", plain(name)))

    make, model = make.upper(), model.upper()
    found = [
        show(other)
        for other, years in YEARS.get(make, {}).items()
        if year in years and other != model and parts(model) < parts(other)
    ]
    # Ram trucks are listed under both names.
    if make == "RAM" and model.isdigit() and year in YEARS["DODGE"]["RAM"]:
        found.append("Dodge Ram")
    if (make, model) == ("DODGE", "RAM"):
        found += [f"Ram {m}" for m, y in YEARS["RAM"].items() if year in y]
    return found


def recognize(text, prior_make=None, prior_model=None, year=None):
    """Return (make, model) in file spelling, or None if no car is mentioned.

    Either part is None when the text leaves it open.
    """
    text = plain(text)
    prior_make = prior_make and prior_make.upper()
    prior_model = prior_model and prior_model.upper()
    for find, name in SAID:
        text = re.sub(find, name, text)

    def beside(start, end, year_counts=True):
        """Is there a make or year next to this name?"""
        before = re.sub(rf"\b{YEAR}[\s,]*$", "", text[:start].rstrip(" ,"))
        if any(m.end() == len(before.rstrip(" ,")) for m in FIND_MAKE.finditer(before)):
            return True
        return year_counts and bool(
            re.search(rf"\b{YEAR}[\s,]*$", text[:start])
            or re.match(rf"[\s,]*{YEAR}\b", text[end:])
        )

    def alone(start, end):
        """Is this name the whole message, apart from a year?"""
        rest = re.sub(rf"\b{YEAR}\b", "", text[:start] + " " + text[end:])
        return not re.search(r"[A-Z0-9]", rest)

    stated = {}
    for m in FIND_MAKE.finditer(text):
        make = SPOKEN[key(m[0])]
        follows = FIND_MODEL.match(text, m.end() + 1)
        if (
            make not in LOOSE_MAKES
            or beside(*m.span())
            or alone(*m.span())
            or (follows and make in MODELS[key(follows[0])])
            or re.search(r"\b(?:MY|A|THE) $", text[: m.start()])
            and make != "MINI"
        ):
            stated[make] = m
    if len(stated) == 1 or (not stated and prior_make):
        for find, name in BADGES.get(next(iter(stated), prior_make), []):
            text = re.sub(find, name, text)

    cars = set()
    for m in FIND_MODEL.finditer(text):
        name = key(m[0])
        options = MODELS[name]
        loose = name in WORDS or len(name) < 3 and name.isalpha()
        number = not re.search(r"[A-Z]", name)
        if number and re.match(
            r"\s*(?:KM|KILOMET|MILE|MI\b|DOLLAR|RPM)", text[m.end() :]
        ):
            continue
        if loose or number:
            waiting = prior_make in options and not prior_model
            if not (
                beside(*m.span(), year_counts=not number)
                or (waiting and (loose or alone(*m.span())))
                or (loose and alone(*m.span()))
            ):
                continue
        allowed = [k for k in options if k in stated]
        if not stated:
            allowed = [prior_make] if prior_make in options else makers(m[0], year)
        cars |= {(k, options[k]) for k in allowed}

    # "Dodge Ram 1500" and "Hyundai Genesis G80": the more exact name wins.
    for make, model in list(cars):
        if model in MAKES and any(k == model for k, _ in cars):
            cars.discard((make, model))
    if cars == {("DODGE", "RAM")} and year and year not in YEARS["DODGE"]["RAM"]:
        return "RAM", None
    if not cars and set(stated) == {"GENESIS"} and year in YEARS["HYUNDAI"]["GENESIS"]:
        return "HYUNDAI", "GENESIS"
    if len(cars) == 1:
        return cars.pop()
    if cars:
        shared = {model for _, model in cars}
        return None, shared.pop() if len(shared) == 1 else None
    if len(stated) == 1:
        (make,) = stated
        if make == prior_make:
            return make, prior_model
        # A reply such as "Dodge" settles whose Grand Caravan it is.
        same = MODELS.get(key(prior_model or ""), {}) if not prior_make else {}
        return make, same.get(make)
    return (None, None) if stated else None
