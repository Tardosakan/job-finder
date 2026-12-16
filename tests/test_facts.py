import json
from pathlib import Path
from typing import Any

import pydantic
import pytest
from factories import ai_facts

from job_finder.extract.facts import (
    FACTS_SCHEMA,
    Facts,
    LanguageReq,
    Place,
    address_places,
    card_facts,
    facts_schema,
)

RECORDED = Path(__file__).parent / "fixtures" / "extract" / "facts_ok.json"


def posting(**fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "title": "Rendszergazda",
        "company": "Példa Kft.",
        "location": None,
        "categories": "[]",
        "requirements": "[]",
        "experience": None,
        "salary": None,
        "employment": "[]",
        "tags": "[]",
    }
    for key, value in fields.items():
        row[key] = json.dumps(value) if isinstance(value, list) else value
    return row


@pytest.mark.parametrize(
    "experience, years, entry",
    [
        ("Pályakezdő/friss diplomás", 0, True),
        ("Nem kell tapasztalat", 0, True),
        ("1-3 év tapasztalat", 1, False),
        ("5-10 év tapasztalat", 5, False),
        ("10 év feletti tapasztalat", 10, False),
        (None, None, False),
    ],
)
def test_card_facts_experience(experience, years, entry):
    facts = card_facts(posting(experience=experience))
    assert (facts.min_years_experience, facts.entry_level_ok) == (years, entry)


def test_card_facts_languages():
    facts = card_facts(
        posting(
            requirements=[
                "1-3 év tapasztalat",
                "Angol középfok",
                "Szlovák felsőfok",
                "Magyar anyanyelvi szint",
                "'B' kat. jogosítvány",
            ]
        )
    )
    assert facts.languages == [
        LanguageReq(language="english", level="intermediate", required=True),
        LanguageReq(language="slovak", level="advanced", required=True),
        LanguageReq(language="hungarian", level="native", required=True),
    ]


def test_card_facts_no_language_needed():
    facts = card_facts(posting(requirements=["Nem kell nyelvtudás"]))
    assert facts.languages == []


@pytest.mark.parametrize(
    "location, mode, places",
    [
        (
            "Hibrid • Budapest XIII.kerület",
            "hybrid",
            [Place(settlement="Budapest", county="Budapest")],
        ),
        (
            "Hibrid • Budapest XIII. kerület",
            "hybrid",
            [Place(settlement="Budapest", county="Budapest")],
        ),
        ("Debrecen", "onsite", [Place(settlement="Debrecen", county=None)]),
        ("Tudáspark - Debrecen", "onsite", [Place(settlement="Debrecen", county=None)]),
        ("Távmunka / Remote", "remote", []),
        (
            "Távmunka / Remote • Budapest VIII.kerület",
            "remote",
            [Place(settlement="Budapest", county="Budapest")],
        ),
        ("Hibrid •", "hybrid", []),
        ("Magyarország", "unknown", []),
        ("Hajdú-Bihar megye", "onsite", [Place(settlement=None, county="Hajdú-Bihar")]),
        (None, "unknown", []),
    ],
)
def test_card_facts_location(location, mode, places):
    facts = card_facts(posting(location=location))
    assert (facts.work_mode, facts.places) == (mode, places)


def test_card_facts_tags_are_required_skills():
    facts = card_facts(posting(tags=["MS OFFICE", "ITIL"]))
    assert facts.skills_required == ["MS OFFICE", "ITIL"]
    assert facts.education_required == "unknown"
    assert facts.salary_period == "unknown"


def test_recorded_facts_parse():
    facts = Facts.model_validate_json(RECORDED.read_text("utf-8"))
    assert facts.work_mode == "hybrid"
    assert facts.education_preferred == "degree"
    assert any(not lang.required for lang in facts.languages)


def test_language_casefolded_and_bad_numbers_dropped():
    data = json.loads(RECORDED.read_text("utf-8"))
    data["languages"] = [{"language": " English ", "level": "basic", "required": True}]
    data["min_years_experience"] = 99
    data["salary_min_huf"] = -5
    data["skills_required"] = [" Linux ", ""]
    facts = Facts.model_validate(data)
    assert facts.languages[0].language == "english"
    assert facts.min_years_experience is None
    assert facts.salary_min_huf is None
    assert facts.skills_required == ["Linux"]


def test_unknown_work_mode_rejected():
    data = json.loads(RECORDED.read_text("utf-8"))
    data["work_mode"] = "sometimes"
    with pytest.raises(pydantic.ValidationError):
        Facts.model_validate(data)


def test_extra_key_rejected():
    data = json.loads(RECORDED.read_text("utf-8"))
    data["mood"] = "great"
    with pytest.raises(pydantic.ValidationError):
        Facts.model_validate(data)


def test_schema_is_strict():
    objects = [FACTS_SCHEMA, *FACTS_SCHEMA.get("$defs", {}).values()]
    assert len(objects) >= 3  # Facts, LanguageReq, Place
    for obj in objects:
        assert obj["additionalProperties"] is False
        assert sorted(obj["required"]) == sorted(obj["properties"])


@pytest.mark.parametrize(
    "locality, region, places",
    [
        ("Budaörs", "Pest megye", [Place(settlement="Budaörs", county="Pest")]),
        ("Budapest", "Budapest", [Place(settlement="Budapest", county="Budapest")]),
        ("Budapest", None, [Place(settlement="Budapest", county="Budapest")]),
        # A multi-place ad, as seen on the live site:
        (
            "Budapest, Tolna",
            "Budapest, Tolna megye",
            [
                Place(settlement="Budapest", county="Budapest"),
                Place(settlement="Tolna", county="Tolna"),
            ],
        ),
        (
            "Szekszárd, Paks",
            "Tolna megye",
            [
                Place(settlement="Szekszárd", county=None),
                Place(settlement="Paks", county=None),
                Place(settlement=None, county="Tolna"),
            ],
        ),
        (None, None, []),
    ],
)
def test_address_places(locality, region, places):
    assert address_places(locality, region) == places


@pytest.mark.parametrize(
    "county", ["Pest", "Pest megye", "Pest vármegye", " Pest  megye "]
)
def test_county_suffix_removed(county):
    assert Place(settlement="Budaörs", county=county).county == "Pest"


def test_address_region_vármegye_removed():
    assert address_places("Budaörs", "Pest vármegye") == [
        Place(settlement="Budaörs", county="Pest")
    ]


FAMILIES = ("IT support / helpdesk", "network")


def test_schema_without_families_has_no_role_family():
    assert "role_family" not in FACTS_SCHEMA["properties"]
    assert facts_schema(()) == FACTS_SCHEMA


def test_schema_with_families_is_an_enum_plus_other():
    schema = facts_schema(FAMILIES)
    prop = schema["properties"]["role_family"]
    assert prop["enum"] == ["IT support / helpdesk", "network", "other"]
    assert "role_family" in schema["required"]
    assert sorted(schema["required"]) == sorted(schema["properties"])
    assert "role_family" not in FACTS_SCHEMA["properties"]  # not changed in place


def test_v4_facts_without_role_family_still_load():
    facts = Facts.model_validate_json(RECORDED.read_text("utf-8"))
    assert facts.role_family is None


def test_role_family_parsed():
    data = json.loads(RECORDED.read_text("utf-8"))
    facts = Facts.model_validate({**data, "role_family": "network"})
    assert facts.role_family == "network"


def test_card_facts_have_no_role_family():
    assert card_facts(posting()).role_family is None


# ---- weekly_hours (extract-v6) ---------------------------------------------


def test_facts_without_weekly_hours_still_load():
    facts = Facts.model_validate(ai_facts().model_dump(exclude={"weekly_hours"}))
    assert facts.weekly_hours is None


def test_schema_always_asks_for_weekly_hours():
    assert "weekly_hours" in facts_schema(())["required"]
    assert "weekly_hours" in facts_schema(("software development",))["required"]


@pytest.mark.parametrize("value", [0, 81, -5])
def test_implausible_weekly_hours_are_dropped(value):
    assert ai_facts(weekly_hours=value).weekly_hours is None


def test_plausible_weekly_hours_are_kept():
    assert ai_facts(weekly_hours=20).weekly_hours == 20


def test_schema_has_no_defaults():
    # Strict structured outputs: every property required, none with a default.
    assert all("default" not in prop for prop in FACTS_SCHEMA["properties"].values())


# ---- qualifications (extract-v7) -------------------------------------------


def test_facts_without_qualifications_still_load():
    old = ai_facts().model_dump(
        exclude={"qualifications_required", "qualifications_preferred"}
    )
    facts = Facts.model_validate(old)
    assert facts.qualifications_required == []
    assert facts.qualifications_preferred == []


def test_schema_always_asks_for_qualifications():
    for families in ((), ("software development",)):
        schema = facts_schema(families)
        for name in ("qualifications_required", "qualifications_preferred"):
            assert name in schema["required"]
            assert schema["properties"][name]["type"] == "array"
            assert schema["properties"][name]["items"] == {"type": "string"}


def test_qualifications_are_cleaned_like_skills():
    facts = ai_facts(qualifications_required=["  B kategóriás   jogosítvány ", " "])
    assert facts.qualifications_required == ["B kategóriás jogosítvány"]


def test_skills_read_as_any_field():
    description = FACTS_SCHEMA["properties"]["skills_required"]["description"]
    assert "skills, tools and methods" in description


# ---- the shown words in English (extract-v8) -------------------------------


def test_facts_without_english_still_load():
    assert (
        Facts.model_validate(ai_facts().model_dump(exclude={"english"})).english is None
    )


def test_schema_always_asks_for_english():
    schema = facts_schema(())
    assert "english" in schema["required"]
    words = schema["$defs"]["EnglishWords"]
    assert set(words["required"]) == set(words["properties"])
    assert words["additionalProperties"] is False
