"""The town table and geo.py: towns, home and km (docs/plan-distance-sort.md)."""

import csv
from pathlib import Path

import pytest

import job_finder
from job_finder.extract.facts import Place
from job_finder.geo import Town, find_town, home_town, job_km, km, nearest_km

TOWNS_CSV = Path(job_finder.__file__).parent / "data" / "hu_towns.csv"


def test_town_table_has_the_settlements():
    rows = list(csv.DictReader(TOWNS_CSV.open(encoding="utf-8")))
    assert 3000 <= len(rows) <= 4500
    by = {(r["name"], r["county"]) for r in rows}
    assert {
        ("Budapest", "Budapest"),
        ("Budaörs", "Pest"),
        ("Debrecen", "Hajdú-Bihar"),
    } <= by


def _town(name: str, county: str | None = None) -> Town:
    town = find_town(name, county)
    assert town is not None, name
    return town


def test_find_town_ignores_case_and_accents():
    assert _town("Szekesfehervar").name == "Székesfehérvár"
    assert _town("SZÉKESFEHÉRVÁR").name == "Székesfehérvár"


def test_exact_spelling_wins_over_the_accentless_one():
    assert _town("Komló").county == "Baranya"
    assert _town("Kömlő").county == "Heves"


def test_shared_name_needs_the_county():
    # "Komlo" is Komló (Baranya) or Kömlő (Heves) once the accents are gone.
    assert find_town("Komlo") is None
    assert _town("Komlo", "Heves").name == "Kömlő"
    assert _town("Komlo", "Heves megye").name == "Kömlő"
    # Komoró and Kömörő share a county too: no guess.
    assert find_town("Komoro", "Szabolcs-Szatmár-Bereg") is None


def test_older_county_name_still_matches():
    # Ads may still say "Csongrád megye" (renamed Csongrád-Csanád in 2020).
    assert _town("Szeged", "Csongrád").county == "Csongrád-Csanád"


def test_unknown_town_is_none():
    assert find_town("Wien") is None
    assert find_town("") is None


def test_home_town_reads_postcode_district_and_county():
    assert home_town("2040 Budaörs") == _town("Budaörs")
    assert home_town("Budapest, XI. kerület") == _town("Budapest")
    assert home_town("Budapest XI. kerület") == _town("Budapest")
    assert home_town("1117 Budapest") == _town("Budapest")
    assert home_town("Szentendre, Pest megye") == _town("Szentendre")
    assert home_town("Komlo, Heves") == _town("Kömlő")
    assert home_town(None) is None
    assert home_town("") is None
    assert home_town("Wien") is None


def test_km_budapest_debrecen():
    assert km(_town("Budapest"), _town("Debrecen")) == pytest.approx(194, abs=3)
    assert km(_town("Budaörs"), _town("Budaörs")) == 0


def test_job_km_takes_the_nearest_settlement():
    home = _town("Budapest")
    places = [
        Place(settlement="Debrecen", county="Hajdú-Bihar"),
        Place(settlement="Budaörs", county="Pest"),
        Place(settlement=None, county="Pest"),
        Place(settlement="Wien", county=None),
    ]
    assert job_km(home, places, "hybrid") == km(home, _town("Budaörs"))
    assert job_km(home, places, "remote") is None
    assert job_km(None, places, "onsite") is None
    assert job_km(home, [Place(settlement=None, county="Pest")], "onsite") is None


@pytest.mark.parametrize(
    ("mode", "kms", "want"),
    [
        ("onsite", [23], 23),
        ("hybrid", [40, 12, None], 12),
        ("unknown", [7], 7),
        ("remote", [5], None),
        ("onsite", [None, None], None),
        ("onsite", [], None),
        ("onsite", [0, 9], 0),  # 0 km is a real figure, not "missing"
    ],
)
def test_nearest_km(mode, kms, want):
    assert nearest_km(mode, kms) == want


def test_home_town_reads_other_postcode_spellings():
    assert home_town("H-2040 Budaörs") == _town("Budaörs")
    assert home_town("HU-2040 Budaörs") == _town("Budaörs")
    assert home_town("Budaörs 2040") == _town("Budaörs")
