"""One-tap apply on the server: the kit, the route, the apply details, the web page."""

from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from test_tailored_web import NOW, OTHER, _db, _master, _stored, _swipe
from test_web import JSON, ME, make_db, web_settings

from job_finder.db import open_db
from job_finder.db.accounts import add_account
from job_finder.db.details import save_detail
from job_finder.sources.base import AdDetail
from job_finder.web.app import create_app


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, *(f"Rendszergazda {n}" for n in range(1, 10)))
    conn = open_db(path)
    add_account(conn, "b", login="b@example.com")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def _ad(db_path, posting_id: int, text: str) -> None:
    conn = _db(db_path)
    save_detail(
        conn,
        posting_id,
        AdDetail(text=text, posted_on=None, valid_through=None, structured={}),
        fetched_at=NOW,
    )
    conn.commit()
    conn.close()


def _kit(client, decision: int, headers=ME):
    return client.get(f"/api/decisions/{decision}/apply", headers=headers)


def test_profession_job_without_cv_is_quick_with_no_pdf(client, db_path):
    decision = _swipe(client, 1)
    kit = _kit(client, decision).json()
    assert (kit["route"], kit["chosen"], kit["email"]) == ("quick", False, None)
    assert kit["url"] == "https://www.profession.hu/allas/x-1"
    assert (kit["tailored_id"], kit["pdf_url"], kit["subject"]) == (None, None, "")
    (row,) = client.get("/api/saved", headers=ME).json()["jobs"]
    assert row["route"] == "quick"


def test_email_in_the_ad_makes_an_email_with_the_cv(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    _ad(db_path, 1, "Önéletrajzát küldje a hr@minta.hu címre.")
    tailored_id = _stored(db_path, decision, "approved")

    kit = _kit(client, decision).json()

    assert (kit["route"], kit["email"]) == ("email", "hr@minta.hu")
    assert kit["subject"] == "Jelentkezés: Rendszergazda 1"
    assert kit["body"].startswith("Tisztelt Címzett!")
    assert "Teszt Elek" in kit["body"]  # the contact's name signs it
    assert kit["pdf_url"] == f"/cv/tailored/{tailored_id}/pdf"
    fields = {f["key"]: f["value"] for f in kit["fields"]}
    assert fields["name"] == "Teszt Elek"
    assert fields["email"] == "teszt@example.com"
    assert "salary" not in fields  # empty fields are left out


def test_route_by_hand_wins_and_can_be_undone(client, db_path):
    decision = _swipe(client, 1)
    url = f"/api/decisions/{decision}/route"

    picked = client.post(url, json={"route": "form"}, headers=JSON).json()
    assert (picked["route"], picked["chosen"]) == ("form", True)

    undone = client.post(url, json={"route": None}, headers=JSON).json()
    assert (undone["route"], undone["chosen"]) == ("quick", False)


def test_route_refuses_another_accounts_job_and_a_bad_route(client, db_path):
    decision = _swipe(client, 1)
    url = f"/api/decisions/{decision}/route"
    assert client.post(url, json={"route": "form"}, headers=OTHER).status_code == 404
    assert client.post(url, json={"route": "fax"}, headers=JSON).status_code == 422
    assert _kit(client, decision, headers=OTHER).status_code == 404


def test_apply_details_are_saved_and_fill_the_kit(client, db_path):
    decision = _swipe(client, 1)
    saved = client.post(
        "/api/settings",
        json={"apply_salary": " 650 000 Ft ", "apply_start": "2 hét"},
        headers=JSON,
    ).json()
    assert (saved["apply_salary"], saved["apply_start"]) == ("650 000 Ft", "2 hét")
    assert saved["apply_sign_off"] == ""

    fields = {f["key"]: f["value"] for f in _kit(client, decision).json()["fields"]}
    assert (fields["salary"], fields["start"]) == ("650 000 Ft", "2 hét")


def test_apply_details_have_a_length_limit(client):
    response = client.post(
        "/api/settings", json={"apply_start": "x" * 201}, headers=JSON
    )
    assert response.status_code == 422


def test_saved_apply_button_opens_the_apply_page(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    _stored(db_path, decision, "approved")

    page = client.get(f"/apply/{decision}", headers=ME)

    assert page.status_code == 200
    soup = BeautifulSoup(page.text, "html.parser")
    pressed = soup.select('[data-route][aria-pressed="true"]')
    assert [b["data-route"] for b in pressed] == ["quick"]
    opener = soup.select_one('a[href="https://www.profession.hu/allas/x-1"]')
    assert opener is not None
    assert soup.select_one(f'[data-applied="{decision}"]') is not None
    assert soup.select('[data-copy="Teszt Elek"]')


def test_apply_page_of_another_account_is_404(client, db_path):
    decision = _swipe(client, 1)
    assert client.get(f"/apply/{decision}", headers=OTHER).status_code == 404


def test_to_apply_tab_is_the_apply_queue(client, db_path):
    # The master CV after the likes: before them, each like would queue a CV request.
    quick_ready, no_cv, email_ready = (_swipe(client, n) for n in (1, 2, 3))
    _master(db_path)
    _stored(db_path, quick_ready, "approved")
    _stored(db_path, email_ready, "approved")
    _ad(db_path, 3, "Please send your CV to jobs@example.com.")

    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")

    order = [int(str(li["data-decision"])) for li in soup.select("[data-decision]")]
    assert order == [email_ready, quick_ready, no_cv]
