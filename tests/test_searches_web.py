"""My searches: each account's own profession.hu keywords (the iPhone design, Part 3b)."""

from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from test_web import ANNA, ANNA_JSON, JSON, ME, add_anna, make_db, web_settings

from job_finder.db import open_db
from job_finder.db.searches import planned_searches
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


def _add(client: TestClient, keyword: str, pages: int = 2, headers=JSON):
    return client.post(
        "/api/searches", json={"keyword": keyword, "pages": pages}, headers=headers
    )


def _keywords(client: TestClient, headers=JSON) -> list[str]:
    return [
        s["keyword"]
        for s in client.get("/api/searches", headers=headers).json()["searches"]
    ]


def test_list_is_only_mine(client):
    before = _keywords(client)
    _add(client, "anna keresése", headers=ANNA_JSON)
    assert _keywords(client) == before
    assert _keywords(client, ANNA_JSON) == ["anna keresése"]


def test_add_normalises_and_lists(client):
    response = _add(client, "  Rendszer  Gazda ", headers=ANNA_JSON)
    assert response.status_code == 200
    body = response.json()
    assert body["max_searches"] == 5
    assert body["max_pages"] == 2
    [search] = body["searches"]
    assert search["keyword"] == "rendszer gazda"
    assert search["pages"] == 2


def test_add_keeps_accents(client):
    _add(client, "hálózatüzemeltető", pages=1, headers=ANNA_JSON)
    [search] = client.get("/api/searches", headers=ANNA_JSON).json()["searches"]
    assert search == {"id": search["id"], "keyword": "hálózatüzemeltető", "pages": 1}


@pytest.mark.parametrize(
    ("keyword", "pages", "text"),
    [
        ("   ", 2, "Type a keyword first."),
        ("x" * 61, 2, "At most 60 characters."),
        ("tesztelő", 0, "1 or 2 pages."),
        ("tesztelő", 3, "1 or 2 pages."),
        *(
            (bad, 2, "Use letters, digits, spaces and + # . - / & only.")
            for bad in ("<script>", "' or 1=1 --", "../../etc", "@everyone", "a$&b")
        ),
    ],
)
def test_add_refuses(client, keyword, pages, text):
    response = _add(client, keyword, pages, headers=ANNA_JSON)
    assert response.status_code == 422
    assert response.json()["detail"] == text
    assert _keywords(client, ANNA_JSON) == []


def test_sixth_is_refused(client):
    for n in range(5):
        assert _add(client, f"kulcsszó {n}", headers=ANNA_JSON).status_code == 200
    response = _add(client, "hatodik", headers=ANNA_JSON)
    assert response.status_code == 422
    assert response.json()["detail"] == "At most 5 searches: remove one first."
    assert len(_keywords(client, ANNA_JSON)) == 5


def test_duplicate_is_409(client):
    _add(client, "tesztelő", headers=ANNA_JSON)
    response = _add(client, "TESZTELŐ ", headers=ANNA_JSON)
    assert response.status_code == 409
    assert response.json()["detail"] == "You already have this search."


def test_remove_only_mine(client, db_path):
    mine = _add(client, "tesztelő").json()["searches"]
    my_id = next(s["id"] for s in mine if s["keyword"] == "tesztelő")
    response = client.post(f"/api/searches/{my_id}/remove", json={}, headers=ANNA_JSON)
    assert response.status_code == 404
    assert response.json()["detail"] == "This search is gone."
    assert "tesztelő" in _keywords(client)

    # Both have it; Anna removes hers: mine stays and the keyword still runs.
    anna_id = _add(client, "tesztelő", headers=ANNA_JSON).json()["searches"][0]["id"]
    response = client.post(
        f"/api/searches/{anna_id}/remove", json={}, headers=ANNA_JSON
    )
    assert response.status_code == 200
    assert response.json()["searches"] == []
    assert "tesztelő" in _keywords(client)
    conn = open_db(db_path)
    assert ("profession", "tesztelő", 2) in planned_searches(conn)
    conn.close()


def test_post_needs_json(client):
    form = {**ME, "Content-Type": "application/x-www-form-urlencoded"}
    response = client.post("/api/searches", content="keyword=x&pages=2", headers=form)
    assert response.status_code == 415
    assert "x" not in _keywords(client)


def _soup(client: TestClient, url: str, headers=ME) -> BeautifulSoup:
    return BeautifulSoup(client.get(url, headers=headers).text, "html.parser")


def test_searches_page_lists_mine(client):
    _add(client, "rendszergazda", headers=ANNA_JSON)
    page = _soup(client, "/searches", ANNA)
    assert page.select_one('button[aria-label="Remove rendszergazda"]') is not None
    field = page.select_one('form[data-search-add] input[name="keyword"]')
    assert field is not None and field["maxlength"] == "60"
    pages = page.select("[data-pages-choice]")
    assert [b.get_text(strip=True) for b in pages] == ["1", "2"]
    assert [b["aria-pressed"] for b in pages] == ["false", "true"]
    assert "Each morning these are looked up" in page.text
    assert page.select_one('a[href="/me"]') is not None  # Back


def test_searches_page_empty(client):
    page = _soup(client, "/searches", ANNA)
    assert "No searches yet." in page.text
    assert not page.select("[data-searches-list] [data-remove-search]")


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


@pytest.mark.parametrize(
    "keyword", ["C# fejlesztő", "UX/UI", "R&D", ".NET", "B2B sales"]
)
def test_job_title_characters_are_fine(client, keyword):
    assert _add(client, keyword, headers=ANNA_JSON).status_code == 200


def test_decomposed_accents_are_the_same_search(client):
    decomposed = "ha\u0301lo\u0301zat"  # "hálózat" as pasted from a PDF or a Mac
    response = _add(client, decomposed, headers=ANNA_JSON)
    assert response.status_code == 200
    assert response.json()["searches"][0]["keyword"] == "hálózat"
    assert _add(client, "hálózat", headers=ANNA_JSON).status_code == 409
