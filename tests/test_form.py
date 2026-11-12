"""The filter form and its cleaning (docs/plan-filters-form.md)."""

import pytest

from job_finder.geo import counties
from job_finder.rank.form import (
    FilterForm,
    clean_form,
    form_from_json,
    form_to_json,
    language_name,
)
from job_finder.rank.prefs import PreferenceError


def _clean(**over):
    args = {
        "places": [], "remote_ok": False, "job_types": [], "level": None,
        "max_years": None, "languages": [], "hide_titles": [],
    }  # fmt: skip
    return clean_form(**{**args, **over})


def test_places_split_into_settlements_and_counties():
    form = _clean(places=["debrecen", "Hajdú-Bihar megye"])
    assert form.settlements == ("Debrecen",)
    assert form.counties == ("Hajdú-Bihar",)


def test_unknown_place_is_named_in_the_error():
    with pytest.raises(PreferenceError, match="Debrecenn"):
        _clean(places=["Debrecenn"])


def test_job_types_tidied_and_may_be_empty():
    assert _clean(job_types=[]).job_types == ()
    form = _clean(job_types=["  Field  tech ", "field tech", ""])
    assert form.job_types == ("Field tech",)
    with pytest.raises(PreferenceError):
        _clean(job_types=["x" * 61])
    with pytest.raises(PreferenceError):
        _clean(job_types=[f"t{i}" for i in range(13)])


def test_max_years_only_with_entry_or_junior():
    assert _clean(level="medior", max_years=3).max_years is None
    assert _clean(level="junior", max_years=3).max_years == 3
    assert _clean(level="entry", max_years=None).max_years is None
    for bad in (0, 31):
        with pytest.raises(PreferenceError):
            _clean(level="junior", max_years=bad)


def test_bad_level():
    with pytest.raises(PreferenceError):
        _clean(level="guru")


def test_languages_by_english_or_hungarian_name():
    form = _clean(languages=["angol", "English", "magyar"])
    assert form.languages == ("english", "hungarian")
    with pytest.raises(PreferenceError, match="klingon"):
        _clean(languages=["klingon"])


def test_language_name():
    assert language_name(" Német ") == "german"
    assert language_name("ukrán") == "ukrainian"
    assert language_name("klingon") is None


def test_hide_titles_tidied_and_limited():
    form = _clean(hide_titles=["  sales ", "SALES", "", "night  shift"])
    assert form.hide_titles == ("sales", "night shift")
    with pytest.raises(PreferenceError):
        _clean(hide_titles=[f"w{i}" for i in range(31)])
    with pytest.raises(PreferenceError):
        _clean(hide_titles=["x" * 61])


def test_json_round_trip():
    form = FilterForm(
        settlements=("Debrecen",), counties=("Pest",), remote_ok=True,
        job_types=("a",), level="junior", max_years=2,
        languages=("english",), hide_titles=("x",),
    )  # fmt: skip
    assert form_from_json(form_to_json(form)) == form
    assert form_from_json(form_to_json(FilterForm())) == FilterForm()


def test_counties():
    assert {"Pest", "Budapest"} <= counties()
