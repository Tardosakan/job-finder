import json

import pydantic
import pytest
from factories import sample_contact, sample_cv

from job_finder.cv.model import (
    CV_SCHEMA,
    IMPORT_SCHEMA,
    Contact,
    ImportAnswer,
    Job,
    MasterCV,
    PortfolioItem,
    Skill,
    load_contact,
    load_master,
)


def _objects(schema: dict) -> list[dict]:
    found = []
    if schema.get("type") == "object":
        found.append(schema)
    for value in schema.values():
        if isinstance(value, dict):
            found += _objects(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    found += _objects(item)
    return found


def test_import_schema_is_strict():
    objects = _objects(IMPORT_SCHEMA)
    assert len(objects) >= 9  # answer, contact, cv and its six item kinds
    for obj in objects:
        assert obj["additionalProperties"] is False
        assert sorted(obj["required"]) == sorted(obj["properties"])


def test_bad_date_rejected():
    job = sample_cv().experience[0].model_dump()
    with pytest.raises(pydantic.ValidationError):
        Job.model_validate({**job, "start": "05/2021"})


def test_sample_cv_round_trips():
    answer = ImportAnswer(
        language="hu", contact=sample_contact(), cv=sample_cv(), unsure=[]
    )
    again = ImportAnswer.model_validate_json(answer.model_dump_json())
    assert again == answer
    assert MasterCV.model_validate_json(sample_cv().model_dump_json()) == sample_cv()


def test_ai_schemas_have_no_nulls():
    # The API refuses the import schema's grammar as too large with nullable unions.
    for schema in (IMPORT_SCHEMA, CV_SCHEMA):
        text = json.dumps(schema)
        assert '"null"' not in text
        assert "anyOf" not in text
    skill = IMPORT_SCHEMA["$defs"]["Skill"]["properties"]["level"]
    assert skill["enum"] == ["", "basic", "intermediate", "advanced", "expert"]


def test_blank_means_none():
    job = Job.model_validate(
        {
            "title": "T",
            "employer": "E",
            "place": "",
            "start": "",
            "end": "2020",
            "current": False,
            "tasks": [],
            "achievements": [],
        }
    )
    assert (job.place, job.start, job.end) == (None, None, "2020")
    assert Skill.model_validate({"name": "Linux", "level": ""}).level is None
    blank = {"name": "N", "email": "", "phone": "", "place": "", "links": []}
    contact = Contact.model_validate({**blank, "birth_date": "", "driving_licence": ""})
    assert (contact.email, contact.birth_date, contact.driving_licence) == (
        None,
        None,
        None,
    )


def test_contact_birth_date_must_be_full_date():
    base = sample_contact().model_dump()
    assert Contact.model_validate({**base, "birth_date": "2002-10-28"}).birth_date == (
        "2002-10-28"
    )
    for bad in ("2002.10.28", "2002-10", "2002-13-01"):
        with pytest.raises(pydantic.ValidationError):
            Contact.model_validate({**base, "birth_date": bad})


def test_load_contact_fills_missing_fields():
    old = {"name": "Teszt Elek", "email": None, "phone": None, "place": None}
    contact = load_contact(json.dumps({**old, "links": []}))
    assert contact.birth_date is None and contact.driving_licence is None


def test_import_schema_has_birth_date_and_licence():
    contact = IMPORT_SCHEMA["$defs"]["Contact"]
    assert {"birth_date", "driving_licence"} <= set(contact["required"])


def test_import_with_partial_birth_date_is_kept_unsure():
    answer = ImportAnswer(
        language="hu", contact=sample_contact(), cv=sample_cv(), unsure=[]
    ).model_dump()
    for partial in ("1990", "1990-05", "1990. május"):
        answer["contact"]["birth_date"] = partial
        read = ImportAnswer.model_validate(answer)
        assert read.contact.birth_date is None
        assert "contact.birth_date" in read.unsure


def test_old_master_row_loads_with_empty_portfolio():
    # Rows saved before the portfolio existed (2026-11-11): no "portfolio", no
    # project "url".
    raw = sample_cv().model_dump()
    del raw["portfolio"]
    for project in raw["projects"]:
        del project["url"]
    cv = load_master(json.dumps(raw))
    assert cv.portfolio == []
    assert all(p.url is None for p in cv.projects)


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "file:///etc/passwd",
        "a b.hu",
        "",
        # Final review, 2026-11-11: edge links that passed and printed oddly.
        "https:x.hu",
        "https://",
        "https:///x.hu",
        "//x",
        "/galeria",
        "x",
    ],
)
def test_portfolio_url_refuses_non_web(url):
    with pytest.raises(pydantic.ValidationError):
        PortfolioItem(name="Galéria", url=url, description=None)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.hu/galeria",
        "github.com/szabo",
        "www.example.com",
        "HTTPS://Example.hu",
    ],
)
def test_portfolio_url_takes_web_addresses(url):
    assert PortfolioItem(name="X", url=url, description=None).url == url


def _import_with(portfolio_url: str, project_url: str) -> ImportAnswer:
    answer = ImportAnswer(
        language="hu", contact=sample_contact(), cv=sample_cv(), unsure=[]
    ).model_dump()
    answer["cv"]["portfolio"][0]["url"] = portfolio_url
    answer["cv"]["projects"][0]["url"] = project_url
    return ImportAnswer.model_validate(answer)


def test_import_mends_a_link_broken_by_a_space():
    # Final review, 2026-11-11: PDF text often breaks a link ("github.com/ szabo");
    # one such link failed the whole import.
    read = _import_with("github.com/ szabo", "example.org/ minta")
    assert read.cv.portfolio[0].url == "github.com/szabo"
    assert read.cv.projects[0].url == "example.org/minta"
    assert {"portfolio[0].url", "projects[0].url"} <= set(read.unsure)


def test_import_drops_a_link_it_cannot_use():
    read = _import_with("javascript:alert(1)", "mailto:x@example.hu")
    assert read.cv.portfolio == []
    assert read.cv.projects[0].url is None
    assert {"portfolio", "projects[0].url"} <= set(read.unsure)


@pytest.mark.parametrize("url", ["example.hu:8080/x", "example.hu/?q=a:b"])
def test_portfolio_url_takes_port_and_query_colons(url):
    assert PortfolioItem(name="X", url=url, description=None).url == url


def test_dropped_link_leaves_no_mark_on_the_next_item():
    answer = ImportAnswer(
        language="hu", contact=sample_contact(), cv=sample_cv(), unsure=[]
    ).model_dump()
    good = dict(answer["cv"]["portfolio"][0])
    answer["cv"]["portfolio"] = [{**good, "url": "javascript:x"}, good]
    read = ImportAnswer.model_validate(answer)
    assert [p.url for p in read.cv.portfolio] == [good["url"]]
    assert "portfolio[0].url" not in read.unsure
