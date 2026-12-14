"""Remove from Saved (2026-12-14): a found job's like becomes a pass, its CV goes."""

from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from test_tailored_web import _db, _master, _stored, _swipe
from test_web import JSON, ME, make_db, web_settings

from job_finder.web.app import create_app


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, *(f"Rendszergazda {n}" for n in range(1, 5)))
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def _remove(client: TestClient, decision: int):
    return client.post(f"/api/decisions/{decision}/remove", headers=JSON)


def _saved_ids(client: TestClient) -> list[int]:
    return [
        j["decision_id"] for j in client.get("/api/saved", headers=ME).json()["jobs"]
    ]


def test_remove_takes_the_job_out_and_keeps_it_out_of_the_feed(client, db_path):
    decision = _swipe(client, 1)
    _master(db_path)
    _stored(db_path, decision)
    assert _remove(client, decision).status_code == 204
    assert decision not in _saved_ids(client)
    conn = _db(db_path)
    swipe = conn.execute("SELECT swipe FROM decisions WHERE id = ?", (decision,))
    assert swipe.fetchone()[0] == "pass"
    cvs = conn.execute(
        "SELECT count(*) FROM tailored_cvs WHERE decision_id = ?", (decision,)
    )
    assert cvs.fetchone()[0] == 0
    conn.close()
    feed = client.get("/api/feed", headers=ME).json()
    assert 1 not in [j["posting_id"] for j in feed["jobs"]]


def test_remove_refuses_an_applied_job(client):
    decision = _swipe(client, 1)
    assert (
        client.post(f"/api/decisions/{decision}/applied", headers=JSON).status_code
        == 200
    )
    assert _remove(client, decision).status_code == 409
    assert decision in [
        j["decision_id"] for j in client.get("/api/saved", headers=ME).json()["jobs"]
    ]


def test_remove_unknown_or_a_pass_is_404(client):
    passed = _swipe(client, 1, "pass")
    assert _remove(client, passed).status_code == 404
    assert _remove(client, 999).status_code == 404


def test_saved_page_has_remove_on_a_found_job(client):
    decision = _swipe(client, 1)
    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")
    button = soup.select_one(f'[data-remove="{decision}"]')
    assert button is not None and "Feed" in button["data-confirm"]
