import re
import unicodedata

from services.common import CATALOGUE, CITIES, MOST_PARTS, NOTES, SCENES, Facts, Visit
from services.vehicles import YEARS, makers, recognize, related, show, spelled

EMERGENCY = "Stop as safely as possible. Avoid further driving. If you are in immediate danger, call 911 in Canada as soon as it is safe to do so. Arrange roadside assistance or a tow."
# The model decides what is dangerous. This is only the backup for when it cannot answer.
# The page has the same check in packages/policy, for when it cannot reach the service.
DANGER = re.compile(
    r"\b(?:cant|cannot|can barely|unable to|wont|hardly|barely|can not) (?:get (?:it|the car) to )?(?:stop|brake|slow down|break(?! (?:the|it|this|that|a)\b))\b"
    r"|(?:brak(?:e|es|ing)|break(?:s|ing)?|pedal).{0,48}(?:floor|(?:go|goes|going|went|drops?|dropped|falls?|fell) (?:all the way|right|straight|way) (?:down|to the bottom)|sink|sank|soft(?!ly)|spongy|fail|gone|gave out|no pressure|lost pressure|not work|arent working|dont work|wont work|doesnt work|hard to stop)"
    r"|(?:lost|losing|no|weak|failed|without|loss of) (?:my |the |all )?(?:brakes?|breaks|braking)"
    r"|(?:engine|car|vehicle).{0,20}(?:on fire|smoking)|(?:flashing|blinking).{0,18}(?:light|engine)|(?:light|engine).{0,18}(?:flashing|blinking)"
)


def urgent(text):
    return bool(
        DANGER.search(" ".join(text.lower().replace("’", "").replace("'", "").split()))
    )


PROBLEMS = [(name, re.compile(note["match"])) for name, note in NOTES.items()]


def problem(text):
    """The general note that fits this message, if any."""
    s = text.upper().replace("’", "'")
    return next((name for name, words in PROBLEMS if words.search(s)), None)


# Used only when the model is unavailable. Otherwise the model decides what to show.
PART = (
    r"\b(?:"
    + "|".join(
        rf"(?P<{part}>{re.escape(view['name'].lower().removesuffix('s'))}"
        rf"|{part.replace('_', ' ').removesuffix('s')})"
        # Longer names first, so that a wheel hub is not taken for a wheel.
        for part, view in sorted(SCENES.items(), key=lambda p: -len(p[0]))
    )
    + r")s?\b"
)
NAMED = re.compile(PART)
ASKS = re.compile(
    r"\b(?:where|show|what)(?:'s| is| are| does| do| exactly| me| where| my| the| an?)* "
    + PART
)


def part(text, words=ASKS):
    """The part in a question such as "where is the caliper?", if any."""
    found = words.search(" ".join(text.lower().replace("’", "'").split()))
    return found and next(p for p in SCENES if found[p])


def named(text):
    """Any part the message names, however it is worded."""
    return part(text, NAMED)


def singular(name):
    return " ".join(name.lower().replace("-", " ").split()).removesuffix("s")


SOLD = {
    singular(name): part["name"]
    for part in CATALOGUE.values()
    for name in (part["name"], *part["also"])
}
SOLD_WORDS = re.compile(
    r"\b(" + "|".join(sorted(map(re.escape, SOLD), key=len, reverse=True)) + r")s?\b"
)
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
PRICE = re.compile(r"\b(?:prices?|pric(?:ed|ing)|costs?|buy|how much)\b")


def sold(name):
    """The catalogue's own name for this part, if it lists it."""
    return SOLD.get(re.sub(r"^(?:front|rear) ", "", singular(name)))


def table(prices, danger, car, history):
    """What to do about prices: "show" them, "ask" for the car, "wait" for safety or None."""
    if not prices:
        return None
    if early(danger, history):
        return "wait"
    # Parts depend on the car, so ask for it first. Asking once is enough.
    if not car and not (history and history[-1].waiting):
        return "ask"
    return "show"


def plain(name):
    """A city name without accents, dots, apostrophes or capitals."""
    name = unicodedata.normalize("NFD", name.lower())
    name = re.sub(r"[^a-z -]", "", name).replace("-", " ")
    return " ".join(re.sub(r"\b(?:saint|ste?)\b", "st", name).split())


TOWNS = {plain(name): city for city in CITIES for name in (city["name"], *city["also"])}
TOWN = re.compile(
    r"\b(" + "|".join(sorted(map(re.escape, TOWNS), key=len, reverse=True)) + r")\b"
)


def town(name):
    """Our listings for this city, if we have it. A province may follow the name."""
    return TOWNS.get(plain(name.split(",")[0]))


def shop_plan(city, danger, history):
    """Whether to "show" repair shops, "ask" for the city, "wait" for safety or None."""
    if not city:
        return None
    if city.lower() == "ask":
        return "ask"
    if early(danger, history):
        return "wait"
    return "show"


def early(danger, history):
    """A first warning stands alone. A driver who was warned before may still ask."""
    return danger and not any(h.danger for h in history)


BOOKING = re.compile(r"\b(?:book(?:ing)?|appointments?|reserve)\b", re.IGNORECASE)


def wants_times(text):
    """Used only when the model is unavailable."""
    return Visit() if BOOKING.search(text) else None


def carried(book, city, history):
    """The booking and its city. An answer to "which city?" goes on with the booking, and
    a city the driver already gave is not asked for again."""
    last = history[-1] if history else None
    if (
        not book
        and last
        and last.book
        and last.shops == "ask"
        and city not in (None, "ask")
    ):
        book = last.book
    if book and city in (None, "ask"):
        known = [h.shops for h in history if h.shops not in (None, "ask")]
        city = known[-1] if known else "ask"
    return book, city


GARAGE = re.compile(
    r"\b(?:find|need|know|recommend|nearest|closest|good|any|where)\b.*"
    r"\b(?:mechanics?|garages?|repair shops?|shops?)\b|\b(?:mechanics?|garages?|shops?) (?:near|in|around)\b"
)


def named_town(text):
    city = TOWN.search(plain(text))
    return TOWNS[city[0]]["name"] if city else None


def wants_shop(text, history):
    """The city for a repair shop, or "ask". Used only when the model is unavailable."""
    city = named_town(text)
    name = city or "ask"
    if GARAGE.search(text.lower()):
        return name
    asked = history and history[-1].shops == "ask"
    return name if asked and city else None


def wants_prices(text, history):
    """Parts to price. Used only when the model is unavailable, like the words above."""
    text = " ".join(text.lower().replace("-", " ").split())
    if PRICE.search(text):
        found = [SOLD[name] for name in SOLD_WORDS.findall(text)]
        return list(dict.fromkeys(found))[:MOST_PARTS]
    # The driver has just named the car we asked for.
    waiting = history and history[-1].waiting
    if waiting and (YEAR.search(text) or recognize(text, None, None, None)):
        return history[-1].prices
    return []


def missing(facts):
    """The one question that would let a recall check go ahead."""
    if facts.model and not facts.make:
        makes = " or ".join(show(m) for m in makers(facts.model))
        year = "" if facts.year else " And what year is it?"
        return f"Which make is your {facts.model}: {makes}?{year}"
    if facts.make and not facts.model:
        year = "" if facts.year else " and year"
        return f"Which {facts.make} model{year} do you have?"
    if facts.model:
        return f"What model year is your {facts.model}?"
    return "Which make, model and year is your vehicle? Please ask about one at a time."


def vehicle(text, prior, year):
    """Return the car in this message, and what still holds from earlier ones."""
    # An earlier car's year must not decide who makes a different one.
    hint = year or (None if prior.make and prior.model else prior.year)
    found = recognize(text, prior.make, prior.model, hint)
    if not found:
        make, model = prior.make, prior.model
        if model and not make and len(options := makers(model, year)) == 1:
            make = show(options[0])
        elif (
            (make, model) == ("Dodge", "Ram")
            and year
            and year not in YEARS["DODGE"]["RAM"]
        ):
            # Later trucks are listed as Ram 1500, Ram 2500 and so on.
            make, model = "Ram", None
        return {"make": make, "model": model}, prior
    make, model = (name and show(name) for name in found)
    if (prior.make and make != prior.make) or (prior.model and model != prior.model):
        # Another car: its year, engine and code are not known yet.
        close = (
            make
            and model
            and prior.make
            and prior.model
            and {model, f"{make} {model}"}
            & set(related(prior.make, prior.model, prior.year))
        )
        prior = Facts(
            system=prior.system,
            recalls=prior.recalls,
            topic=prior.topic,
            year=prior.year if close else None,
        )
    return {"make": make, "model": model}, prior


# "Which one is serious?" still means the recalls that were just listed.
FOLLOW_UP = re.compile(
    r"\bWHICH (?:ONES?|IS|ARE|OF)\b|\b(?:THEM|THEY|THOSE|THESE)\b"
    r"|\bTHE (?:FIRST|SECOND|THIRD|LAST|OTHER) ONES?\b|\b\d{4}-\d{3}\b"
)


def extract(text: str, prior: Facts):
    text = spelled(text)
    before = prior
    s = text.upper()
    changes = {}
    if year := re.search(r"\b(?:19|20)\d\d\b(?!-\d{3}\b)", s):
        changes["year"] = int(year[0])
    car, prior = vehicle(text, prior, changes.get("year"))
    changes.update(car)
    if engine := re.search(r"\b(\d)[.,](\d)\s*(?:L(?:IT(?:ER|RE)S?)?)?\b", s):
        changes["engine"] = engine[1] + "." + engine[2] + " L"
    if code := re.search(r"\b[PBCU]\d{4}\b", s):
        changes["code"] = code[0]
    if platform := re.search(r"\b(ADA|AD|MD|CN7|GD|PD)\b", s):
        changes["platform"] = platform[0] if platform[0] in ("AD", "ADA") else "other"
    brakes = re.search(r"\bBRAK|\bROTORS?\b|\bCALIPERS?\b", s)
    ignition = re.search(
        r"\bIGNITION\b|\bSPARK PLUG|\bCOILS?\b|\bMISFIR|\bSHAK|\bIDLE\b|\bP030\d\b", s
    )
    asked = re.search(r"\bRECALL", s) or (before.recalls and FOLLOW_UP.search(s))
    topic = problem(text)
    # A short reply such as "2.0 L" keeps the current topic.
    if brakes or ignition or asked or topic:
        changes["topic"] = topic
        changes["recalls"] = bool(asked)
        if brakes and ignition:
            changes["system"] = None
        elif brakes:
            changes["system"] = "brakes"
        elif ignition:
            changes["system"] = "ignition"
        else:
            changes["system"] = "all" if asked else None
    facts = Facts.model_validate(prior.model_dump() | changes)
    car = (before.year, before.make, before.model)
    answered = before.recalls and all(car)
    if answered and not asked and car == (facts.year, facts.make, facts.model):
        # The recalls were shown. Do not bring them up again until asked.
        facts.recalls = False
        facts.system = None if facts.system == "all" else facts.system
    return facts
