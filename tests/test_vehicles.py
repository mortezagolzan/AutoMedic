"""Recognizing cars. A wrong match is worse than a question, so doubt means None."""

import json

import pytest

from ingest import recalls
from services.common import ROOT, Facts
from services.policy import extract
from services.vehicles import MAKES, YEARS, recognize, related, show
from tests.test_corpus import FIXTURE


def car(text, facts=None):
    found = extract(text, facts or Facts())
    return found.make, found.model, found.year


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2019 Civic brakes squeal", ("Honda", "Civic", 2019)),
        ("my honda crv, 2018", ("Honda", "CR-V", 2018)),
        ("2020 F150", ("Ford", "F-150", 2020)),
        ("2017 Elantra", ("Hyundai", "Elantra", 2017)),
        ("2017 elantra gt", ("Hyundai", "Elantra GT", 2017)),
        ("Mazda 3 2015", ("Mazda", "Mazda3", 2015)),
        ("2018 BMW 330i", ("BMW", "3 Series", 2018)),
        ("2016 Mercedes C300", ("Mercedes-Benz", "C Class", 2016)),
        ("2020 Chevy Silverado 2500", ("Chevrolet", "Silverado", 2020)),
        ("VW Golf GTI 2017", ("Volkswagen", "GTI", 2017)),
        ("2015 Dodge Ram 1500", ("Ram", "1500", 2015)),
        ("2009 Dodge Ram", ("Dodge", "Ram", 2009)),
        ("2012 Hyundai Genesis", ("Hyundai", "Genesis", 2012)),
        ("2019 Genesis G70", ("Genesis", "G70", 2019)),
        ("2015 Chrysler Town and Country", ("Chrysler", "Town & Country", 2015)),
        ("2016 Grand Caravan", ("Dodge", "Grand Caravan", 2016)),
        ("2014 Range Rover Evoque", ("Land Rover", "Range Rover Evoque", 2014)),
        ("2015 Honda Fit", ("Honda", "Fit", 2015)),
        ("2019 Escape", ("Ford", "Escape", 2019)),
        ("Ford F-150 with an Optima battery", ("Ford", "F-150", None)),
        ("the pilot light is on, 2017 Honda Civic", ("Honda", "Civic", 2017)),
        # Not enough to be sure.
        ("brakes do not fit right, 2018 Honda", ("Honda", None, 2018)),
        ("focus on the brakes", (None, None, None)),
        ("my mini van shakes", (None, None, None)),
        ("I drove 1500 km", (None, None, None)),
        ("Ram, 1500 km since the service", ("Ram", None, None)),
        ("2015 Dodge Ram", ("Ram", None, 2015)),
        ("2022 Grand Caravan", (None, "Grand Caravan", 2022)),
        ("Civic or Corolla, 2018", (None, None, 2018)),
        ("2020 Peugeot 208", (None, None, 2020)),
    ],
)
def test_recognition(text, expected):
    assert car(text) == expected


def test_every_listed_name_is_recognized():
    # Police trucks named after a base model, and a stray plus sign.
    unusual = ("POLICE INTERCEPTOR", "SWIFT +")
    for make, models in YEARS.items():
        for model, years in models.items():
            assert show(model).upper() == model
            if not model.startswith(unusual):
                text = f"{years[0]} {show(make)} {show(model)}"
                assert recognize(text, year=years[0]) == (make, model)


def test_another_car_does_not_inherit_details():
    first = extract("2017 Hyundai Elantra 2.0 L P0302 recalls?", Facts())
    second = extract("and a Honda Civic?", first)
    assert (second.make, second.model) == ("Honda", "Civic")
    assert second.year is second.engine is second.code is None
    assert second.recalls


def test_replies_complete_the_same_car():
    first = extract("Any recalls for my Ford?", Facts())
    assert car("it is an Escape, 2019", first) == ("Ford", "Escape", 2019)
    van = extract("Any recalls for my Grand Caravan?", Facts())
    assert car("2016", van) == ("Dodge", "Grand Caravan", 2016)
    assert car("Dodge", van)[:2] == ("Dodge", "Grand Caravan")
    honda = extract("2018 Honda Civic", Facts())
    assert car("my Honda brakes squeal", honda) == ("Honda", "Civic", 2018)


def test_similar_listings():
    assert "Elantra GT" in related("Hyundai", "Elantra", 2017)
    assert "Elantra GT" not in related("Hyundai", "Elantra", 2010)
    assert related("Ram", "1500", 2012) == ["Dodge Ram"]


def test_names_come_from_the_official_file(tmp_path):
    out = tmp_path / "vehicles.json"
    recalls.write_names(FIXTURE, out)
    table = json.loads(out.read_text())
    assert 2017 in table["HYUNDAI"]["ELANTRA"]
    assert all(
        set(years) <= set(YEARS[make][model])
        for make, models in table.items()
        for model, years in models.items()
    )


def test_vin_checks_are_https_and_every_make_is_listed():
    assert set(YEARS) == set(MAKES)
    for make in json.loads((ROOT / "data/makes.json").read_text()):
        assert make.get("vinCheckUrl", "https://").startswith("https://")


@pytest.mark.parametrize(
    ("text", "make", "model"),
    [
        ("civix 2012", "Honda", "Civic"),
        ("2017 hyundai elentra", "Hyundai", "Elantra"),
        ("2015 toyta corola", "Toyota", "Corolla"),
        ("2018 honda acord", "Honda", "Accord"),
        ("in summer 2012 it stalled", None, None),
        ("steering since 2012", None, None),
        ("civil 2012", None, None),
    ],
)
def test_a_small_typing_mistake_still_finds_the_car(text, make, model):
    facts = extract(text, Facts())
    assert (facts.make, facts.model) == (make, model)
