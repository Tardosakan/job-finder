"""Hand-added jobs in the web app (docs/plan-add-job.md, Tasks 4 and 5)."""

from datetime import datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from factories import sample_ad
from fastapi.testclient import TestClient
from test_web import JSON, add_anna, make_db, web_settings

from job_finder.db import open_db
from job_finder.db.decisions import mark_applied
from job_finder.web.app import create_app

ANNA_JSON = {
    "Tailscale-User-Login": "anna@example.com",
    "Content-Type": "application/json",
}


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, "Rendszergazda")
    add_anna(path)
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def _add(client, text: str = sample_ad("hu"), link: str | None = None, headers=JSON):
    return client.post("/api/added", json={"text": text, "link": link}, headers=headers)


def _saved(client, headers=JSON) -> list[dict]:
    return client.get("/api/saved", headers=headers).json()["jobs"]


def _requests(db_path: Path) -> list[tuple[str, int]]:
    conn = open_db(db_path)
    try:
        rows = conn.execute("SELECT kind, decision_id FROM ai_requests ORDER BY id")
        return [tuple(r) for r in rows]
    finally:
        conn.close()


# ---- POST /api/added ---------------------------------------------------------------


def test_add_lists_the_job_in_saved_as_reading(client):
    response = _add(client, link="https://example.com/job")

    assert response.status_code == 200
    body = response.json()
    assert body["short"] is False
    (row,) = _saved(client)
    assert row["decision_id"] == body["decision_id"]
    assert row["posting_id"] == body["posting_id"]
    assert (row["added"], row["reading"]) == (True, "queued")
    assert row["title"] == "Added job"  # until the worker reads it
    assert row["url"] == "https://example.com/job"


def test_add_short_paste_is_saved_with_a_warning(client):
    response = _add(client, text="Rendszergazda\nPélda Kft.")

    assert response.status_code == 200
    assert response.json()["short"] is True
    assert len(_saved(client)) == 1


@pytest.mark.parametrize(
    ("text", "link", "detail"),
    [
        ("   \n\t ", None, "Paste the ad first."),
        ("x" * 30_001, None, "That's too long: at most 30,000 characters."),
        (
            sample_ad("hu"),
            "ftp://example.com/job",
            "The link must start with http:// or https://.",
        ),
        (
            sample_ad("hu"),
            "https://" + "x" * 2000,
            "The link must start with http:// or https://.",
        ),
    ],
)
def test_add_refuses_bad_input(client, text, link, detail):
    response = _add(client, text=text, link=link)

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert _saved(client) == []


def test_add_keeps_emoji_and_any_script(client, db_path):
    text = "Ügyfélszolgálat 🎧\n" + "Служба поддержки " * 50
    _add(client, text=text)

    conn = open_db(db_path)
    stored = conn.execute("SELECT text FROM posting_details").fetchone()[0]
    assert stored == text.strip()  # kept as pasted, only trimmed at the ends
    conn.close()


def test_add_starts_the_cv_when_a_like_would(client, db_path):
    from test_tailored_web import _master  # an approved CV; CV after like is on

    _master(db_path)
    decision_id = _add(client).json()["decision_id"]

    assert _requests(db_path) == [("job_read", decision_id), ("cv_tailor", decision_id)]


def test_added_job_is_not_in_the_feed(client):
    posting_id = _add(client).json()["posting_id"]

    feed = client.get("/api/feed", headers=JSON).json()
    assert posting_id not in [row["posting_id"] for row in feed["jobs"]]


# ---- heading, read again, remove ---------------------------------------------------


def test_heading_sets_title_and_company(client):
    decision_id = _add(client).json()["decision_id"]

    response = client.post(
        f"/api/added/{decision_id}/heading",
        json={"title": " Rendszergazda ", "company": ""},
        headers=JSON,
    )

    assert response.status_code == 204
    (row,) = _saved(client)
    assert (row["title"], row["company"]) == ("Rendszergazda", None)


@pytest.mark.parametrize("title", ["   ", "x" * 201])
def test_heading_refuses_a_bad_title(client, title):
    decision_id = _add(client).json()["decision_id"]

    response = client.post(
        f"/api/added/{decision_id}/heading",
        json={"title": title, "company": None},
        headers=JSON,
    )

    assert response.status_code == 422


def test_read_again_after_a_failure(client, db_path):
    decision_id = _add(client).json()["decision_id"]
    assert (
        client.post(f"/api/added/{decision_id}/read", headers=JSON).status_code == 409
    )
    conn = open_db(db_path)
    conn.execute(
        "UPDATE ai_requests SET status = 'failed', error = 'added.error.unread'"
    )
    conn.commit()
    conn.close()
    assert _saved(client)[0]["reading"] == "failed"

    assert (
        client.post(f"/api/added/{decision_id}/read", headers=JSON).status_code == 204
    )

    assert _saved(client)[0]["reading"] == "queued"


def test_remove_deletes_the_job(client):
    decision_id = _add(client).json()["decision_id"]

    assert (
        client.post(f"/api/added/{decision_id}/remove", headers=JSON).status_code == 204
    )

    assert _saved(client) == []


def test_remove_refuses_an_applied_job(client, db_path):
    decision_id = _add(client).json()["decision_id"]
    conn = open_db(db_path)
    profile_id = conn.execute("SELECT profile_id FROM decisions").fetchone()[0]
    mark_applied(
        conn, profile_id, decision_id, at=datetime.now().astimezone(), by="hand"
    )
    conn.commit()
    conn.close()

    assert (
        client.post(f"/api/added/{decision_id}/remove", headers=JSON).status_code == 409
    )
    assert len(_saved(client)) == 1


def test_found_job_is_not_editable(client):
    posting_id = client.get("/api/feed", headers=JSON).json()["jobs"][0]["posting_id"]
    decision_id = client.post(
        "/api/decisions", json={"posting_id": posting_id, "swipe": "like"}, headers=JSON
    ).json()["decision_id"]

    for path in ("heading", "read", "remove"):
        response = client.post(
            f"/api/added/{decision_id}/{path}",
            json={"title": "x", "company": None},
            headers=JSON,
        )
        assert response.status_code == 404, path
    assert _saved(client)[0]["added"] is False
    assert _saved(client)[0]["reading"] is None


# ---- another account ---------------------------------------------------------------


def test_another_account_never_reaches_my_added_job(client):
    added = _add(client).json()
    decision_id, posting_id = added["decision_id"], added["posting_id"]

    assert _saved(client, ANNA_JSON) == []
    for path in ("heading", "read", "remove"):
        response = client.post(
            f"/api/added/{decision_id}/{path}",
            json={"title": "x", "company": None},
            headers=ANNA_JSON,
        )
        assert response.status_code == 404, path
    assert client.get(f"/api/jobs/{posting_id}", headers=ANNA_JSON).status_code == 404
    assert (
        client.post(f"/api/decisions/{decision_id}/cv", headers=ANNA_JSON).status_code
        == 404
    )
    assert len(_saved(client)) == 1


def test_my_added_job_has_a_detail(client):
    posting_id = _add(client).json()["posting_id"]

    response = client.get(f"/api/jobs/{posting_id}", headers=JSON)

    assert response.status_code == 200
    assert response.json()["posting_id"] == posting_id


# ---- Task 5: the Saved page --------------------------------------------------------


def _saved_html(client, tab: str = "") -> BeautifulSoup:
    response = client.get(f"/saved{tab and '?tab=' + tab}", headers=JSON)
    assert response.status_code == 200
    return BeautifulSoup(response.text, "html.parser")


def _row(soup: BeautifulSoup, decision_id: int):
    row = soup.select_one(f'[data-decision="{decision_id}"]')
    assert row is not None
    return row


def test_saved_has_add_a_job_even_when_empty(client):
    soup = _saved_html(client)

    # In the top bar, as Android's (2026-11-19): it no longer pushes the tabs down.
    link = soup.select_one('header.jf-topbar a[href="/saved/add"]')
    assert link is not None and "Add a job" in link.get_text()


def test_add_page_has_the_form(client):
    response = client.get("/saved/add", headers=JSON)

    assert response.status_code == 200
    soup = BeautifulSoup(response.text, "html.parser")
    assert soup.select_one("textarea[name=text]:not([maxlength])") is not None
    assert soup.select_one("input[name=link][type=url]") is not None
    assert "Add a job" in soup.get_text()


def test_added_row_while_reading(client):
    added = _add(client).json()
    decision_id = added["decision_id"]

    row = _row(_saved_html(client), decision_id)

    assert row.select_one(".saved-added") is not None  # the "Added" label
    title = row.select_one(".jf-row__title")
    assert title is not None and "Added job" in title.get_text()
    # No link pasted, yet the row opens the job's own detail page (as on Android).
    link = row.select_one("a.saved-row__link")
    assert link is not None and link["href"] == f"/saved/job/{added['posting_id']}"
    assert "Reading the ad…" in row.get_text()
    assert row.select_one(f'[data-edit="{decision_id}"]') is not None
    assert row.select_one(f'[data-remove="{decision_id}"]') is not None


def test_added_row_after_a_failed_read(client, db_path):
    added = _add(client, link="https://example.com/job").json()
    decision_id = added["decision_id"]
    conn = open_db(db_path)
    conn.execute("UPDATE ai_requests SET status = 'failed'")
    conn.commit()
    conn.close()

    row = _row(_saved_html(client), decision_id)

    assert "Couldn't read the ad" in row.get_text()
    assert row.select_one(f'[data-read="{decision_id}"]') is not None
    link = row.select_one("a.saved-row__link")
    assert link is not None and link["href"] == f"/saved/job/{added['posting_id']}"


def test_applied_added_row_has_no_remove(client, db_path):
    decision_id = _add(client).json()["decision_id"]
    conn = open_db(db_path)
    profile_id = conn.execute("SELECT profile_id FROM decisions").fetchone()[0]
    mark_applied(
        conn, profile_id, decision_id, at=datetime.now().astimezone(), by="hand"
    )
    conn.commit()
    conn.close()

    row = _row(_saved_html(client, "applied"), decision_id)

    assert row.select_one("[data-remove]") is None
    assert row.select_one("[data-edit]") is not None


def test_found_row_has_none_of_it(client):
    posting_id = client.get("/api/feed", headers=JSON).json()["jobs"][0]["posting_id"]
    decision_id = client.post(
        "/api/decisions", json={"posting_id": posting_id, "swipe": "like"}, headers=JSON
    ).json()["decision_id"]

    row = _row(_saved_html(client), decision_id)

    # Remove is on found jobs too since 2026-12-14 (tests/test_saved_remove.py).
    for selector in (".saved-added", "[data-edit]", "[data-read]"):
        assert row.select_one(selector) is None, selector


# ---- An added job's detail (docs/superpowers/plans/2026-11-17-web-saved-applied.md) --


def _detail(client, posting_id: int, headers=JSON):
    return client.get(f"/saved/job/{posting_id}", headers=headers)


def test_added_row_links_to_its_detail(client):
    added = _add(client, link="https://example.com/job").json()

    row = _row(_saved_html(client), added["decision_id"])

    link = row.select_one("a.saved-row__link")
    assert link is not None and link["href"] == f"/saved/job/{added['posting_id']}"
    assert not link.has_attr("target")  # the same tab: Back returns to Saved
    assert "open_in_new" not in row.get_text()


def test_added_job_detail_page(client):
    posting_id = _add(client, link="https://example.com/job").json()["posting_id"]

    response = _detail(client, posting_id)

    assert response.status_code == 200
    soup = BeautifulSoup(response.text, "html.parser")
    title = soup.select_one("h2.jf-detail__title")
    assert title is not None and title.get_text(strip=True) == "Added job"
    # Back lands on the job's own row in Saved, not at the top of the page.
    back = f'header a[href="/saved#saved-{posting_id}"]'
    assert soup.select_one(back) is not None
    assert _saved_html(client).select_one(f"#saved-{posting_id}") is not None
    assert soup.select_one("[data-decide]") is None  # no decision bar from Saved
    open_ad = soup.select_one("a.detail-link")
    assert open_ad is not None and open_ad["href"] == "https://example.com/job"


def test_added_job_without_a_link_has_no_open_ad(client):
    posting_id = _add(client).json()["posting_id"]

    response = _detail(client, posting_id)

    assert response.status_code == 200
    soup = BeautifulSoup(response.text, "html.parser")
    assert soup.select_one(".jf-detail__body") is not None
    assert soup.select_one("a.detail-link") is None
    assert "open_in_new" not in response.text
    # No site to name: the top bar says what it is, not "the site".
    bar = soup.select_one("header .jf-topbar__title")
    assert bar is not None and bar.get_text(strip=True) == "Added job"


def test_added_job_detail_is_per_account(client):
    # A job with its own title and company: neither may show to another account.
    added = _add(client).json()
    heading = {"title": "Titkos Rendszergazda", "company": "Minta Kft."}
    client.post(
        f"/api/added/{added['decision_id']}/heading", json=heading, headers=JSON
    )
    mine = _detail(client, added["posting_id"])
    assert "Titkos Rendszergazda" in mine.text and "Minta Kft." in mine.text

    response = _detail(client, added["posting_id"], headers=ANNA_JSON)

    assert response.status_code == 404
    for word in ("Titkos Rendszergazda", "Minta Kft.", "Added job"):
        assert word not in response.text


def test_a_found_job_has_no_saved_detail(client):
    posting_id = client.get("/api/feed", headers=JSON).json()["jobs"][0]["posting_id"]

    assert _detail(client, posting_id).status_code == 404


def test_add_page_has_paste_and_limits(client):
    page = BeautifulSoup(client.get("/saved/add", headers=JSON).text, "html.parser")
    form = page.select_one("form[data-added]")
    assert form is not None
    assert form["data-max"] == "30000"
    paste = form.select_one("button[data-paste]")
    assert paste is not None and paste.has_attr("hidden")
    assert paste.get_text(strip=True) == "Paste"
    too_long = form.select_one("[data-too-long]")
    assert too_long is not None and too_long.has_attr("hidden")
    assert "too long" in too_long.text
