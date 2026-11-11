"""The town table and geo.py: towns, home and km (docs/plan-distance-sort.md)."""

import csv
from pathlib import Path

import job_finder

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
