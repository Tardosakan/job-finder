"""Saved › Applied: the search and an applied job's page (docs/plan-saved-search.md)."""

from datetime import datetime

import pytest
from bs4 import BeautifulSoup
from factories import ai_facts
from fastapi.testclient import TestClient
from test_web import (
    ANNA,
    JSON,
    ME,
    add_anna,
    applied,
    make_db,
    swipe,
    text_of,
    web_settings,
)

from job_finder.db import open_db
from job_finder.db.briefs import Brief, save_brief
from job_finder.db.extractions import save_extraction
from job_finder.extract.facts import EnglishWords
from job_finder.web.app import create_app

NOW = datetime(2026, 12, 17, 12, 0).astimezone()
SILENT = "The ad doesn't say what the company does."


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "jobs.db"
    make_db(path, "Műszaki ügyfélszolgálat", "Rendszergazda")
    conn = open_db(path)
    english = EnglishWords(
        title="Technical support",
        key_tasks=["Answering calls"],
        skills_required=[],
        qualifications_required=[],
    )
    facts = ai_facts(key_tasks=["Hívások"], skills_required=[])
    save_extraction(
        conn,
        1,
        model="m",
        prompt_version="v",
        facts=facts.model_copy(update={"english": english}),
        error=None,
        created_at=NOW,
    )
    conn.execute("UPDATE postings SET company = 'Örömhír Kft.' WHERE id = 1")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path):
    return TestClient(create_app(web_settings(db_path)))


def apply_to(client, posting_id: int) -> None:
    assert applied(client, swipe(client, posting_id).json()["decision_id"]).is_success


def write(db_path, sql: str = "", brief: Brief | None = None) -> None:
    conn = open_db(db_path)
    if sql:
        conn.execute(sql)
    if brief:
        save_brief(conn, 1, brief, at=NOW)
    conn.commit()
    conn.close()


def page(client, posting_id: int = 1, headers=ME):
    return client.get(f"/saved/job/{posting_id}", headers=headers)


def test_an_applied_row_opens_its_page_and_can_be_searched(client):
    apply_to(client, 1)
    soup = BeautifulSoup(
        client.get("/saved?tab=applied", headers=ME).text, "html.parser"
    )
    link = soup.select_one("a.saved-row__link")
    assert link is not None and link["href"] == "/saved/job/1"
    assert not link.has_attr("target")
    row = soup.select_one(".saved-row")
    assert row is not None
    words = str(row["data-search"])
    assert words == "muszaki ugyfelszolgalat technical support oromhir kft."
    assert soup.select_one("[data-saved-search]") is not None
    [job] = client.get("/api/saved", headers=ME).json()["jobs"]
    assert job["search"] == words


def test_to_apply_has_no_search(client):
    swipe(client, 1)
    html = client.get("/saved", headers=ME).text
    assert "data-saved-search" not in html
    assert "data-search=" not in html


def test_the_page_has_the_brief_and_no_score(client, db_path):
    apply_to(client, 1)
    write(db_path, brief=Brief("Cég.", "A company.", "Munka.", "A job."))
    text = text_of(page(client))
    for shown in ("In short", "A company.", "A job.", "Answering calls", "Applied "):
        assert shown in text
    assert "Why this score" not in text
    assert "jf-score" not in text
    out = client.get("/api/jobs/1", headers=ME).json()["applied"]
    assert (out["company"], out["job"]) == ("A company.", "A job.")
    client.post("/api/settings", json={"language": "hu"}, headers=JSON)
    text = text_of(page(client))
    assert "Röviden" in text and "Cég." in text and "Munka." in text


def test_an_ad_silent_about_the_company_says_so(client, db_path):
    apply_to(client, 1)
    write(db_path, brief=Brief(None, None, "Munka.", "A job."))
    assert SILENT in text_of(page(client))
    assert client.get("/api/jobs/1", headers=ME).json()["applied"]["company"] == SILENT


def test_the_page_works_before_the_brief_is_written(client):
    apply_to(client, 1)
    response = page(client)
    assert response.status_code == 200
    assert "In short" not in response.text
    assert SILENT not in text_of(response)


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE postings SET closed_at = '2026-01-02'",
        "UPDATE postings SET last_seen = '2026-01-02'",
        "UPDATE postings SET title = 'Senior mérnök'",  # my senior rule hides it
    ],
)
def test_an_old_closed_or_hidden_ad_still_opens(client, db_path, change):
    apply_to(client, 1)
    write(db_path, change)
    assert page(client).status_code == 200
    assert client.get("/api/jobs/1", headers=ME).status_code == 200


def test_only_my_own_applied_jobs_open(client, db_path):
    add_anna(db_path)
    apply_to(client, 1)
    swipe(client, 2)
    assert page(client, 2).status_code == 404  # saved, not applied to
    assert page(client, headers=ANNA).status_code == 404
    assert client.get("/api/jobs/1", headers=ANNA).json()["applied"] is None
