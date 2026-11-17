"""Part 2: each request speaks its account's language (docs/plan-languages.md)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_web import JSON, ME, make_db, web_settings

from job_finder.db import open_db
from job_finder.db.accounts import add_account
from job_finder.web.app import create_app
from job_finder.web.strings import catalogue, js_strings, t, use_language

ANNA = {"Tailscale-User-Login": "anna@example.com"}


@pytest.fixture(autouse=True)
def english_after():
    """use_language() in a test must not reach the next one."""
    yield
    use_language("en")


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, "Rendszergazda", "Linux rendszergazda")
    conn = open_db(path)
    add_account(conn, "anna", login="anna@example.com", language="hu")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def test_t_follows_the_language():
    use_language("hu")
    assert t("offline.retry") == catalogue("hu")["offline.retry"] == "Újra"
    use_language("en")
    assert t("offline.retry") == "Retry"


def test_js_strings_follow_the_language():
    use_language("hu")
    assert js_strings()["not_saved"] == catalogue("hu")["js.not_saved"]


def test_two_accounts_each_get_their_language(client):
    for _ in range(3):
        assert '<html lang="hu"' in client.get("/me", headers=ANNA).text
        assert '<html lang="en"' in client.get("/me", headers=ME).text


def test_api_labels_follow_the_language(client):
    for headers, language in ((ANNA, "hu"), (ME, "en")):
        feed = client.get("/api/feed", headers=headers).json()
        job = client.get(
            f"/api/jobs/{feed['jobs'][0]['posting_id']}", headers=headers
        ).json()
        assert job["score_label"].startswith(catalogue(language)["detail.score"])


def test_settings_language_round_trip(client):
    assert client.get("/api/settings", headers=ME).json()["language"] == "en"
    answer = client.post("/api/settings", headers=JSON, json={"language": "hu"})
    assert answer.status_code == 200
    assert answer.json()["language"] == "hu"
    assert '<html lang="hu"' in client.get("/", headers=ME).text


def test_settings_rejects_other_languages(client):
    answer = client.post("/api/settings", headers=JSON, json={"language": "de"})
    assert answer.status_code == 422
    assert client.get("/api/settings", headers=ME).json()["language"] == "en"


def test_me_has_the_language_switch(client):
    page = client.get("/me", headers=ANNA).text
    assert 'data-language-choice="hu" aria-pressed="true"' in page
    assert 'data-language-choice="en" aria-pressed="false"' in page
    assert catalogue("hu")["me.language"] in page
