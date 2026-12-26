import re

from services.common import Facts

EMERGENCY = "Stop as safely as possible. Avoid further driving. If you are in immediate danger, call 911 in Canada as soon as it is safe to do so. Arrange roadside assistance or a tow."
DANGER = re.compile(
    r"\b(?:cant|cannot|can barely|unable to|wont|hardly|barely|can not) (?:get (?:it|the car) to )?(?:stop|brake|slow down)\b"
    r"|(?:brak(?:e|es|ing)|pedal).{0,48}(?:floor|sink|sank|soft|spongy|fail|gone|gave out|no pressure|lost pressure|not work|arent working|dont work|wont work|doesnt work|hard to stop)"
    r"|(?:lost|losing|no|weak|failed|without|loss of) (?:my |the |all )?(?:brakes?|braking)"
    r"|(?:engine|car|vehicle).{0,20}(?:on fire|smoking)|(?:flashing|blinking).{0,18}(?:light|engine)|(?:light|engine).{0,18}(?:flashing|blinking)"
)


def urgent(text):
    return bool(
        DANGER.search(" ".join(text.lower().replace("’", "").replace("'", "").split()))
    )


def extract(text: str, prior: Facts):
    s = text.upper()
    changes = {}
    if re.search(
        r"\b(KIA|FORD|HONDA|TOYOTA|MAZDA|NISSAN|CHEVROLET|SONATA|TUCSON|ACCENT|CIVIC|COROLLA|ELANTRA (?:GT|TOURING)|BMW)\b",
        s,
    ):
        changes.update(make="other", model="other")
    elif re.search(r"\bELANTRA\b", s):
        changes.update(make="Hyundai", model="Elantra")
    if year := re.search(r"\b(?:19|20)\d\d\b", s):
        changes["year"] = int(year[0])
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
    asked = re.search(r"\bRECALL", s)
    # A short reply such as "2.0 L" keeps the current topic.
    if brakes or ignition or asked:
        changes["recalls"] = bool(asked)
        if brakes and ignition:
            changes["system"] = None
        elif brakes:
            changes["system"] = "brakes"
        else:
            changes["system"] = "ignition" if ignition else "all"
    return Facts.model_validate(prior.model_dump() | changes)
