"""My searches: each account picks its jobs from the built-in list
(docs/superpowers/specs/2026-11-18-job-list-design.md)."""

import json
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from test_web import ANNA, ANNA_JSON, JSON, ME, add_anna, make_db, web_settings

from job_finder.db import open_db
from job_finder.db.accounts import account_by_name
from job_finder.db.jobs import MAX_ACCOUNT_JOBS, picked_jobs
from job_finder.jobs import load_jobs
from job_finder.web.app import create_app


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, "Rendszergazda")
    add_anna(path)
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def _add(client: TestClient, job: str, headers=JSON):
    return client.post("/api/searches", json={"job": job}, headers=headers)


def _ids(client: TestClient, headers=JSON) -> list[str]:
    return [
        j["id"] for j in client.get("/api/searches", headers=headers).json()["jobs"]
    ]


def test_list_is_only_mine(client):
    before = _ids(client)
    _add(client, "helpdesk", headers=ANNA_JSON)
    assert _ids(client) == before
    assert _ids(client, ANNA_JSON) == ["helpdesk"]


def test_pick_by_id(client, db_path):
    response = _add(client, "system-administrator", headers=ANNA_JSON)
    assert response.status_code == 200
    body = response.json()
    assert body["max_jobs"] == MAX_ACCOUNT_JOBS == 15
    assert body["jobs"] == [
        {"id": "system-administrator", "name": "system administrator", "field": "it"}
    ]
    conn = open_db(db_path)
    anna = account_by_name(conn, "anna")
    assert anna is not None
    assert picked_jobs(conn, anna.id) == ["system-administrator"]
    conn.close()


def test_names_in_the_accounts_language(client):
    client.post("/api/settings", json={"language": "hu"}, headers=ANNA_JSON)
    body = _add(client, "system-administrator", headers=ANNA_JSON).json()
    assert body["jobs"][0]["name"] == "rendszergazda"
    page = BeautifulSoup(client.get("/searches", headers=ANNA).text, "html.parser")
    chip = page.select_one(
        '[data-searches-list] button[data-remove-job="system-administrator"]'
    )
    assert chip is not None and "rendszergazda" in chip.text


@pytest.mark.parametrize("job", ["rendszergazda", "no-such-job", "", "<script>"])
def test_unknown_job_is_422(client, job):
    response = _add(client, job, headers=ANNA_JSON)
    assert response.status_code == 422
    assert response.json()["detail"] == "Pick a job from the list."
    assert _ids(client, ANNA_JSON) == []


def test_sixteenth_is_refused(client):
    ids = list(load_jobs())[:16]
    for job in ids[:15]:
        assert _add(client, job, headers=ANNA_JSON).status_code == 200
    response = _add(client, ids[15], headers=ANNA_JSON)
    assert response.status_code == 422
    assert response.json()["detail"] == "At most 15 jobs: remove one first."
    assert len(_ids(client, ANNA_JSON)) == 15


def test_duplicate_is_409(client):
    _add(client, "helpdesk", headers=ANNA_JSON)
    response = _add(client, "helpdesk", headers=ANNA_JSON)
    assert response.status_code == 409
    assert response.json()["detail"] == "You already have this job."


def test_remove(client):
    _add(client, "helpdesk", headers=ANNA_JSON)
    _add(client, "it-support", headers=ANNA_JSON)
    response = client.post("/api/searches/helpdesk/remove", json={}, headers=ANNA_JSON)
    assert response.status_code == 200
    assert [j["id"] for j in response.json()["jobs"]] == ["it-support"]


def test_remove_only_mine(client):
    _add(client, "helpdesk")
    response = client.post("/api/searches/helpdesk/remove", json={}, headers=ANNA_JSON)
    assert response.status_code == 404
    assert response.json()["detail"] == "This job is no longer in your list."
    assert "helpdesk" in _ids(client)


def test_post_needs_json(client):
    form = {**ME, "Content-Type": "application/x-www-form-urlencoded"}
    response = client.post("/api/searches", content="job=helpdesk", headers=form)
    assert response.status_code == 415
    assert "helpdesk" not in _ids(client)


def test_job_list_api_returns_the_whole_list(client):
    response = client.get("/api/jobs/list", headers=ME)
    assert response.status_code == 200
    jobs = response.json()["jobs"]
    assert len(jobs) == len(load_jobs())
    first = jobs[0]
    entry = load_jobs()[first["id"]]
    assert first == {
        "id": entry.id,
        "hu": entry.hu,
        "en": entry.en,
        "also": list(entry.also),
        "field": entry.field,
    }


def _soup(client: TestClient, url: str, headers=ME) -> BeautifulSoup:
    return BeautifulSoup(client.get(url, headers=headers).text, "html.parser")


def test_searches_page_lists_mine_and_embeds_the_list(client):
    _add(client, "helpdesk", headers=ANNA_JSON)
    page = _soup(client, "/searches", ANNA)
    assert page.select_one('button[aria-label="Remove helpdesk"]') is not None
    assert page.select_one('input[name="job"]') is not None
    assert not page.select("[data-pages-choice]")  # no pages setting any more
    embedded = page.select_one("script#jf-job-list")
    assert embedded is not None
    assert len(json.loads(embedded.text)) == len(load_jobs())
    assert "Pick the jobs you want." in page.text
    assert page.select_one('a[href="/me"]') is not None  # Back


def test_searches_page_empty(client):
    page = _soup(client, "/searches", ANNA)
    assert "No jobs yet." in page.text
    assert not page.select("[data-searches-list] [data-remove-job]")


def test_me_links_searches(client):
    link = _soup(client, "/me").select_one('a[href="/searches"]')
    assert link is not None and "My searches" in link.text


def test_empty_feed_links_searches(client):
    # Anna hides nothing: she passes the one job, and the Feed is empty.
    client.post(
        "/api/decisions", json={"posting_id": 1, "swipe": "pass"}, headers=ANNA_JSON
    )
    page = _soup(client, "/?view=cards", ANNA)
    assert page.select_one('.jf-empty a[href="/searches"]') is not None
