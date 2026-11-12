"""Distances through the web app: home from the approved CV (docs/plan-distance-sort.md)."""

import html
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from factories import card, sample_contact, sample_cv
from fastapi.testclient import TestClient
from test_web import ME, my_account, web_settings

from job_finder.db import open_db
from job_finder.db.cv import approve, save_draft
from job_finder.db.postings import upsert_cards
from job_finder.web.app import create_app
from job_finder.web.strings import t

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)
JOBS = {
    "Near": "Budaörs",
    "Far": "Hibrid • Debrecen",
    "Remote": "Távmunka • Budapest",
    "Nowhere": None,
}


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    conn = open_db(path)
    my_account(conn)
    cards = [
        replace(card(n), title=title, location=place)
        for n, (title, place) in enumerate(JOBS.items(), start=1)
    ]
    upsert_cards(conn, cards, seen_on=date.today(), run_id=None)
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def approve_home(db_path: Path, place: str | None, language: str = "hu") -> None:
    conn = open_db(db_path)
    contact = sample_contact().model_copy(update={"place": place})
    cv_id = save_draft(
        conn,
        1,
        language=language,  # type: ignore[arg-type]
        origin="import",
        cv=sample_cv(),
        contact=contact,
        unsure=[],
        at=NOW,
    )
    approve(conn, 1, cv_id, at=NOW)
    conn.commit()
    conn.close()


def kms(client: TestClient, sort: str = "score") -> dict[str, int | None]:
    response = client.get(f"/api/feed?sort={sort}", headers=ME)
    assert response.status_code == 200
    return {row["title"]: row["distance_km"] for row in response.json()["jobs"]}


def test_distance_from_the_approved_cvs_town(client, db_path):
    approve_home(db_path, "Budapest")
    got = kms(client)
    assert got["Near"] is not None and got["Near"] < 20
    assert got["Far"] is not None and 190 < got["Far"] < 200
    assert got["Remote"] is None  # remote, though the ad names Budapest
    assert got["Nowhere"] is None


def test_distance_sort_puts_jobs_without_a_distance_last(client, db_path):
    approve_home(db_path, "Budapest")
    assert list(kms(client, "distance"))[:2] == ["Near", "Far"]


def test_new_home_changes_the_next_feed(client, db_path):
    approve_home(db_path, "Budapest")
    assert kms(client)["Far"] != 0
    approve_home(db_path, "4024 Debrecen")
    assert kms(client)["Far"] == 0


def test_a_draft_town_does_not_count(client, db_path):
    approve_home(db_path, "Budapest")
    conn = open_db(db_path)
    contact = sample_contact().model_copy(update={"place": "Debrecen"})
    save_draft(
        conn,
        1,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=contact,
        unsure=[],
        at=NOW,
    )
    conn.commit()
    conn.close()
    assert kms(client)["Far"] != 0


def test_english_cv_gives_home_when_there_is_no_hungarian_one(client, db_path):
    approve_home(db_path, "Debrecen", language="en")
    assert kms(client)["Far"] == 0


def test_distance_sort_without_home_says_why(client):
    assert set(kms(client).values()) == {None}
    page = html.unescape(client.get("/?view=list&sort=distance", headers=ME).text)
    assert t("list.no_home") in page
    assert t("list.sort.distance") in page


def test_no_home_note_only_on_the_distance_sort(client):
    page = html.unescape(client.get("/?view=list&sort=score", headers=ME).text)
    assert t("list.no_home") not in page


def test_list_rows_show_the_km(client, db_path):
    approve_home(db_path, "Budapest")
    page = html.unescape(client.get("/?view=list&sort=distance", headers=ME).text)
    assert t("list.no_home") not in page
    soup = BeautifulSoup(page, "html.parser")
    circles = [c.get_text(" ", strip=True) for c in soup.select(".jf-row .row-km")]
    bands = [c.get("data-band") for c in soup.select(".jf-row .row-km")]
    assert bands[:2] == ["near", "far"]  # Budaörs, Debrecen
    assert circles[0].endswith("km") and circles[1].startswith("19")
    assert "remote" in bands
    assert not soup.select(".jf-row > .jf-score")  # the circle replaces the score


def test_the_apps_detail_shows_the_km_too(client, db_path):
    approve_home(db_path, "Budapest")
    rows = client.get("/api/feed", headers=ME).json()["jobs"]
    near = next(r for r in rows if r["title"] == "Near")
    detail = client.get(f"/api/jobs/{near['posting_id']}", headers=ME).json()
    place = next(f["text"] for f in detail["facts"] if f["icon"] == "location_on")
    assert place == f"Budaörs · {near['distance_km']} km"


def test_a_town_that_is_not_found_gets_the_note_with_how_to_fix_it(client, db_path):
    approve_home(db_path, "Wien")  # on the CV, but not a Hungarian town
    page = html.unescape(client.get("/?view=list&sort=distance", headers=ME).text)
    assert t("list.no_home") in page
    assert "Szentendre, Pest" in t("list.no_home")  # how to write it so it is found
