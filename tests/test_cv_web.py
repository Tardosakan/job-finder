import base64
from datetime import datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup, Tag
from factories import sample_contact, sample_cv
from fastapi.testclient import TestClient
from test_web import web_settings

from job_finder.db import open_db
from job_finder.db.accounts import add_account, set_language
from job_finder.db.cv import approve, get_cv, save_draft
from job_finder.db.requests import (
    finish_request,
    latest_request,
    queue_request,
    request_input,
)
from job_finder.web.app import LOGIN_HEADER, create_app

NOW = datetime(2026, 10, 27, 9, 0).astimezone()
A = {LOGIN_HEADER: "a@example.com", "Content-Type": "application/json"}
B = {LOGIN_HEADER: "b@example.com", "Content-Type": "application/json"}
PDF = b"%PDF-1.4 a made-up CV"


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    conn = open_db(path)
    add_account(conn, "a", login="a@example.com")
    add_account(conn, "b", login="b@example.com")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def _db(db_path: Path):
    return open_db(db_path)


def _draft(db_path: Path, *, unsure=(), cv=None) -> int:
    conn = _db(db_path)
    cv_id = save_draft(
        conn,
        1,
        language="hu",
        origin="import",
        cv=cv or sample_cv(),
        contact=sample_contact(),
        unsure=list(unsure),
        at=NOW,
    )
    conn.commit()
    conn.close()
    return cv_id


def _upload(client: TestClient, data: bytes = PDF, headers=A, name="cv.pdf"):
    body = {"filename": name, "pdf_base64": base64.b64encode(data).decode()}
    return client.post("/api/cv/import", json=body, headers=headers)


def test_upload_queues_import(client, db_path):
    response = _upload(client)
    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    conn = _db(db_path)
    request = latest_request(conn, 1, "cv_import")
    assert request is not None
    assert request.input_name == "cv.pdf"
    assert request_input(conn, request.id) == PDF


def test_upload_not_pdf_400(client):
    assert _upload(client, b"GIF89a").status_code == 400
    bad = {"filename": "cv.pdf", "pdf_base64": "not base64!"}
    assert client.post("/api/cv/import", json=bad, headers=A).status_code == 400


def test_upload_too_big_413(client):
    assert _upload(client, PDF + b"x" * (5 * 1024 * 1024)).status_code == 413


def test_second_upload_while_open_409(client, db_path):
    assert _upload(client).status_code == 200
    assert _upload(client).status_code == 409
    assert _upload(client, headers=B).status_code == 200  # another account's own


def test_new_upload_drops_older_pdfs(client, db_path):
    _upload(client)
    conn = _db(db_path)
    first = latest_request(conn, 1, "cv_import")
    assert first is not None
    finish_request(conn, first.id, "failed", at=NOW, error="cv.error.ai_down")
    conn.commit()
    _upload(client)
    assert request_input(conn, first.id) is None


def test_upload_must_be_json(client):
    response = client.post(
        "/api/cv/import",
        files={"pdf": ("cv.pdf", PDF, "application/pdf")},
        headers={LOGIN_HEADER: "a@example.com"},
    )
    assert response.status_code == 415


def test_state_shows_highlights(client, db_path):
    cv = sample_cv()
    jobs = [cv.experience[0], cv.experience[1].model_copy(update={"end": "2021"})]
    _draft(
        db_path,
        unsure=["skills[0].level"],
        cv=cv.model_copy(update={"experience": jobs}),
    )

    state = client.get("/api/cv", headers=A).json()

    [shown] = state["cvs"]
    assert shown["status"] == "draft"
    assert shown["contact"]["name"] == "Teszt Elek"
    highlights = {(h["path"], h["reason"]) for h in shown["highlights"]}
    assert highlights == {
        ("skills[0].level", "cv.flag.unsure"),
        ("experience[1].end", "cv.flag.end_before_start"),
    }
    assert client.get("/api/cv", headers=B).json()["cvs"] == []


def test_edit_field_and_bad_value_422(client, db_path):
    cv_id = _draft(db_path)
    ok = client.post(
        f"/api/cv/{cv_id}/field", json={"path": "goal", "value": "Új cél"}, headers=A
    )
    assert ok.status_code == 200
    assert ok.json()["cv"]["goal"] == "Új cél"
    lines = client.post(
        f"/api/cv/{cv_id}/field",
        json={"path": "experience[0].tasks", "value": ["Egy", "Kettő"]},
        headers=A,
    )
    assert lines.json()["cv"]["experience"][0]["tasks"] == ["Egy", "Kettő"]
    current = client.post(
        f"/api/cv/{cv_id}/field",
        json={"path": "experience[0].current", "value": "false"},
        headers=A,
    )
    assert current.json()["cv"]["experience"][0]["current"] is False
    bad = client.post(
        f"/api/cv/{cv_id}/field",
        json={"path": "experience[0].start", "value": "05/2021"},
        headers=A,
    )
    assert bad.status_code == 422


def test_edit_fields_all_or_nothing(client, db_path):
    # Contact or summary: every changed field in one request. A refused one leaves
    # the others unsaved too, so the page and the CV never half-match.
    cv_id = _draft(db_path)
    before = client.get("/api/cv", headers=A)
    bad = client.post(
        f"/api/cv/{cv_id}/fields",
        json={"values": {"goal": "Új cél", "experience[0].start": "05/2021"}},
        headers=A,
    )
    assert bad.status_code == 422
    assert client.get("/api/cv", headers=A).json() == before.json()
    ok = client.post(
        f"/api/cv/{cv_id}/fields",
        json={"values": {"goal": "Új cél", "contact.name": "Minta Béla"}},
        headers=A,
    )
    assert ok.status_code == 200
    assert ok.json()["cv"]["goal"] == "Új cél"
    other = {"values": {"goal": "Hacked"}}
    assert (
        client.post(f"/api/cv/{cv_id}/fields", json=other, headers=B).status_code == 404
    )


def test_other_account_404(client, db_path):
    cv_id = _draft(db_path)
    field = {"path": "goal", "value": "Hacked"}
    assert (
        client.post(f"/api/cv/{cv_id}/field", json=field, headers=B).status_code == 404
    )
    remove = {"path": "projects[0]"}
    assert (
        client.post(f"/api/cv/{cv_id}/remove", json=remove, headers=B).status_code
        == 404
    )
    assert (
        client.post(f"/api/cv/{cv_id}/approve", json={}, headers=B).status_code == 404
    )
    conn = _db(db_path)
    stored = get_cv(conn, 1, cv_id)
    assert stored is not None
    assert (stored.status, stored.cv) == ("draft", sample_cv())


def test_remove_item(client, db_path):
    cv_id = _draft(db_path)
    response = client.post(
        f"/api/cv/{cv_id}/remove", json={"path": "projects[0]"}, headers=A
    )
    assert response.status_code == 200
    assert response.json()["cv"]["projects"] == []


def test_approve_queues_translation_once(client, db_path):
    cv_id = _draft(db_path)
    first = client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A)
    assert first.status_code == 200
    assert first.json()["status"] == "approved"
    client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A)

    conn = _db(db_path)
    rows = conn.execute(
        "SELECT kind, source_cv_id FROM ai_requests WHERE kind = 'cv_translate'"
    ).fetchall()
    assert [tuple(r) for r in rows] == [("cv_translate", cv_id)]


def _filters_requests(db_path) -> list[tuple]:
    conn = _db(db_path)
    rows = conn.execute(
        "SELECT kind, source_cv_id FROM ai_requests WHERE kind = 'filters_draft'"
    ).fetchall()
    return [tuple(r) for r in rows]


def test_first_approval_of_an_empty_account_queues_a_filters_draft_once(
    client, db_path
):
    cv_id = _draft(db_path)
    assert (
        client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A).status_code == 200
    )
    client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A)  # still queued
    assert _filters_requests(db_path) == [("filters_draft", cv_id)]


@pytest.mark.parametrize("state", ["filled", "confirmed"])
def test_approving_again_queues_no_draft_once_the_form_exists(client, db_path, state):
    conn = _db(db_path)
    conn.execute("UPDATE profiles SET filters_state = ? WHERE id = 1", (state,))
    conn.commit()
    cv_id = _draft(db_path)
    client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A)
    again = _draft(db_path)  # a re-import
    client.post(f"/api/cv/{again}/approve", json={}, headers=A)
    assert _filters_requests(db_path) == []


def test_approving_a_translation_queues_no_filters_draft(client, db_path):
    conn = _db(db_path)
    en = save_draft(
        conn, 1, language="en", origin="translation", cv=sample_cv(),
        contact=sample_contact(), unsure=[], at=NOW,
    )  # fmt: skip
    conn.commit()
    client.post(f"/api/cv/{en}/approve", json={}, headers=A)
    assert _filters_requests(db_path) == []


def test_filters_draft_is_for_the_approving_account_only(client, db_path):
    cv_id = _draft(db_path)
    client.post(f"/api/cv/{cv_id}/approve", json={}, headers=B)  # not B's CV: 404
    assert _filters_requests(db_path) == []


def test_approve_again_retries_failed_translation(client, db_path):
    cv_id = _draft(db_path)
    client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A)
    conn = _db(db_path)
    failed = latest_request(conn, 1, "cv_translate")
    assert failed is not None
    finish_request(conn, failed.id, "failed", at=NOW, error="cv.error.ai_down")
    conn.commit()

    client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A)

    retried = latest_request(conn, 1, "cv_translate")
    assert retried is not None
    assert (retried.id != failed.id, retried.status) == (True, "queued")


def test_approve_translation_queues_nothing(client, db_path):
    conn = _db(db_path)
    hu = save_draft(
        conn,
        1,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(conn, 1, hu, at=NOW)
    en = save_draft(
        conn,
        1,
        language="en",
        origin="translation",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    conn.commit()
    assert client.post(f"/api/cv/{en}/approve", json={}, headers=A).status_code == 200
    count = conn.execute("SELECT count(*) FROM ai_requests").fetchone()[0]
    assert count == 0


def test_refused_request_shows_cap(client, db_path):
    conn = _db(db_path)
    request_id = queue_request(conn, 1, "cv_import", at=NOW, input=PDF)
    finish_request(conn, request_id, "refused", at=NOW, error="cv.error.cap")
    conn.commit()
    [request] = client.get("/api/cv", headers=A).json()["requests"]
    assert request["status"] == "refused"
    assert "$5.00" in request["message"]


def test_refused_request_shows_daily_limit(client, db_path):
    conn = _db(db_path)
    request_id = queue_request(conn, 1, "cv_import", at=NOW, input=PDF)
    finish_request(conn, request_id, "refused", at=NOW, error="cv.error.daily_limit")
    conn.commit()
    [request] = client.get("/api/cv", headers=A).json()["requests"]
    assert request["message"] == (
        "Today's AI allowance for your account is used up. It starts again at midnight."
    )


def _page(client: TestClient) -> BeautifulSoup:
    response = client.get("/cv", headers={LOGIN_HEADER: "a@example.com"})
    assert response.status_code == 200
    return BeautifulSoup(response.text, "html.parser")


def test_cv_page_renders(client, db_path):
    empty = _page(client)
    assert empty.select_one("input[type=file][accept='application/pdf']") is not None
    assert empty.select_one("[data-approve]") is None

    _draft(db_path, unsure=["skills[0].level"])
    page = _page(client)
    # One language, short rows: a field's flag shows on its item's row.
    flagged = page.select(".cv-row__flag")
    assert len(flagged) == 1
    parent = flagged[0].find_parent("details")
    assert parent is not None and parent["data-section"] == "skills"
    assert page.select_one("[data-approve]") is not None
    assert page.select_one("[data-path]") is None  # fields are on the edit page


def test_cv_page_waits_for_open_request(client):
    _upload(client)
    assert _page(client).select_one("[data-waiting]") is not None


def test_me_links_cv(client, db_path):
    response = client.get("/me", headers={LOGIN_HEADER: "a@example.com"})
    page = BeautifulSoup(response.text, "html.parser")
    link = page.select_one("a[href='/cv']")
    assert link is not None
    assert "Not uploaded" in link.text
    _draft(db_path)
    response = client.get("/me", headers={LOGIN_HEADER: "a@example.com"})
    assert "Draft to check" in response.text


def test_refused_translation_offers_retry(client, db_path):
    cv_id = _draft(db_path)
    client.post(f"/api/cv/{cv_id}/approve", json={}, headers=A)
    conn = _db(db_path)
    request = latest_request(conn, 1, "cv_translate")
    assert request is not None
    finish_request(conn, request.id, "refused", at=NOW, error="cv.error.cap")
    conn.commit()
    retry = _page(client).select_one(".jf-banner [data-approve]")
    assert retry is not None and retry["data-approve"] == str(cv_id)


def test_new_import_remakes_a_translated_other_language(client, db_path):
    conn = _db(db_path)
    hu = save_draft(
        conn,
        1,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(conn, 1, hu, at=NOW)
    en = save_draft(
        conn,
        1,
        language="en",
        origin="translation",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(conn, 1, en, at=NOW)
    conn.commit()
    newer = _draft(db_path)  # a newer Hungarian CV, read from a new upload

    client.post(f"/api/cv/{newer}/approve", json={}, headers=A)

    request = latest_request(conn, 1, "cv_translate")
    assert request is not None
    assert (request.status, request.source_cv_id) == ("queued", newer)


def test_new_import_keeps_an_imported_other_language(client, db_path):
    conn = _db(db_path)
    en = save_draft(
        conn,
        1,
        language="en",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(conn, 1, en, at=NOW)
    conn.commit()
    hu = _draft(db_path)
    client.post(f"/api/cv/{hu}/approve", json={}, headers=A)
    assert latest_request(conn, 1, "cv_translate") is None


def test_contact_in_body_is_highlighted(client, db_path):
    _draft(
        db_path, cv=sample_cv().model_copy(update={"goal": "Teszt Elek, rendszergazda"})
    )
    [shown] = client.get("/api/cv", headers=A).json()["cvs"]
    assert {"path": "goal", "reason": "cv.flag.contact_in_body"} in [
        {"path": h["path"], "reason": h["reason"]} for h in shown["highlights"]
    ]


def test_clear_required_field_readable_error(client, db_path):
    cv_id = _draft(db_path)
    cleared = client.post(
        f"/api/cv/{cv_id}/field",
        json={"path": "experience[0].title", "value": ""},
        headers=A,
    )
    assert cleared.status_code == 422
    assert cleared.json()["detail"] == "Job title can't be empty."
    contact = client.post(
        f"/api/cv/{cv_id}/field", json={"path": "contact.name", "value": ""}, headers=A
    )
    assert contact.json()["detail"] == "Name can't be empty."
    date = client.post(
        f"/api/cv/{cv_id}/field",
        json={"path": "experience[0].start", "value": "05/2021"},
        headers=A,
    )
    assert "YYYY" in date.json()["detail"]


def test_api_cv_view_has_the_pages_sections(client, db_path):
    _draft(db_path, unsure=["skills[0].level"])

    view = client.get("/api/cv/view", headers=A).json()

    assert [r["kind"] for r in view["state"]["requests"]] == []
    [shown] = view["cvs"]
    assert (shown["language"], shown["status"]) == ("hu", "draft")
    names = [s["name"] for s in shown["sections"]]
    assert names[:2] == ["contact", "goal"]
    assert "experience" in names and "skills" in names
    skills = next(s for s in shown["sections"] if s["name"] == "skills")
    assert skills["removable"] is True
    level = next(
        f for f in skills["items"][0]["fields"] if f["path"] == "skills[0].level"
    )
    assert level["kind"] == "choice" and level["choices"][0] == ""
    assert level["flag"]
    contact = shown["sections"][0]["items"][0]["fields"]
    assert any(f["value"] == "Teszt Elek" for f in contact)
    labels = {f["path"]: (f["kind"], f["label"]) for f in contact}
    assert labels["contact.birth_date"] == ("text", "Birth date (YYYY-MM-DD)")
    assert labels["contact.driving_licence"] == ("text", "Driving licence")
    assert client.get("/api/cv/view", headers=B).json()["cvs"] == []


# ---- Android step 15: item edits, adds and the mirror line ------------------------


def _approved_pair(db_path: Path) -> tuple[int, int]:
    conn = _db(db_path)
    ids = []
    for language in ("hu", "en"):
        cv_id = save_draft(
            conn,
            1,
            language=language,
            origin="import" if language == "hu" else "translation",
            cv=sample_cv(),
            contact=sample_contact(),
            unsure=[],
            at=NOW,
        )
        approve(conn, 1, cv_id, at=NOW)
        ids.append(cv_id)
    conn.commit()
    conn.close()
    return ids[0], ids[1]


def test_save_item_mirrors(client, db_path):
    hu, en = _approved_pair(db_path)
    body = {
        "item": "experience[0]",
        "values": {"employer": "Új Kft.", "title": "Rendszergazda"},
    }
    response = client.post(f"/api/cv/{hu}/item", json=body, headers=A)
    assert response.status_code == 200
    assert response.json()["cv"]["experience"][0]["title"] == "Rendszergazda"
    conn = _db(db_path)
    other = get_cv(conn, 1, en)
    assert other is not None and other.cv.experience[0].employer == "Új Kft."
    request = latest_request(conn, 1, "cv_mirror")
    assert request is not None and request.status == "queued"
    [line] = [
        r
        for r in client.get("/api/cv", headers=A).json()["requests"]
        if r["kind"] == "cv_mirror"
    ]
    assert line["open"] and line["message"] == "English updating…"


def test_save_item_bad_value_422(client, db_path):
    hu, _ = _approved_pair(db_path)
    body = {"item": "experience[0]", "values": {"start": "05/2021"}}
    response = client.post(f"/api/cv/{hu}/item", json=body, headers=A)
    assert response.status_code == 422
    assert "From" in response.json()["detail"]


def test_add_item_in_both(client, db_path):
    hu, en = _approved_pair(db_path)
    body = {"section": "skills", "values": {"name": "Bash", "level": ""}}
    response = client.post(f"/api/cv/{hu}/add", json=body, headers=A)
    assert response.status_code == 200
    assert response.json()["cv"]["skills"][-1]["name"] == "Bash"
    conn = _db(db_path)
    other = get_cv(conn, 1, en)
    assert other is not None and other.cv.skills[-1].name == "Bash"


def test_add_item_bad_section_422(client, db_path):
    hu, _ = _approved_pair(db_path)
    body = {"section": "goal", "values": {}}
    assert client.post(f"/api/cv/{hu}/add", json=body, headers=A).status_code == 422


def test_item_and_add_other_account_404(client, db_path):
    hu, _ = _approved_pair(db_path)
    item = {"item": "experience[0]", "values": {"title": "x"}}
    assert client.post(f"/api/cv/{hu}/item", json=item, headers=B).status_code == 404
    add = {"section": "skills", "values": {"name": "x"}}
    assert client.post(f"/api/cv/{hu}/add", json=add, headers=B).status_code == 404


def test_item_must_be_same_site_json(client, db_path):
    hu, _ = _approved_pair(db_path)
    form = client.post(
        f"/api/cv/{hu}/item",
        data={"item": "experience[0]"},
        headers={LOGIN_HEADER: "a@example.com"},
    )
    assert form.status_code in (400, 415, 422)
    cross = client.post(
        f"/api/cv/{hu}/item",
        json={"item": "experience[0]", "values": {}},
        headers={**A, "Sec-Fetch-Site": "cross-site"},
    )
    assert cross.status_code == 403


def test_view_items_have_summaries_and_sections_a_blank(client, db_path):
    _approved_pair(db_path)
    [hu, _] = client.get("/api/cv/view", headers=A).json()["cvs"]
    sections = {s["name"]: s for s in hu["sections"]}
    job = sections["experience"]["items"][0]
    assert (job["title"], job["subtitle"]) == (
        "Helpdesk munkatárs – Példa Kft.",
        "2023-03 – now",
    )
    assert sections["skills"]["items"][0]["title"] == "Linux · intermediate"
    assert sections["contact"]["items"][0]["title"] == "Teszt Elek"
    assert sections["goal"]["items"][0]["title"] == "Rendszergazda szeretnék lenni."
    blank = sections["experience"]["blank"]
    assert [f["path"] for f in blank["fields"]][:2] == ["title", "employer"]
    assert all(f["value"] in (None, [], False) for f in blank["fields"])
    assert sections["goal"]["blank"] is None


def test_refused_mirror_retry(client, db_path):
    hu, _ = _approved_pair(db_path)
    conn = _db(db_path)
    request_id = queue_request(
        conn, 1, "cv_mirror", at=NOW, input=b"[]", source_cv_id=hu
    )
    finish_request(conn, request_id, "refused", at=NOW, error="cv.error.cap")
    conn.commit()
    [line] = [
        r
        for r in client.get("/api/cv", headers=A).json()["requests"]
        if r["kind"] == "cv_mirror"
    ]
    assert line["status"] == "refused" and "$5.00" in line["message"]

    response = client.post("/api/cv/mirror/retry", json={}, headers=A)
    assert response.status_code == 200 and response.json()["open"]
    again = latest_request(_db(db_path), 1, "cv_mirror")
    assert again is not None and again.id != request_id
    assert request_input(_db(db_path), again.id) == b"[]"
    assert client.post("/api/cv/mirror/retry", json={}, headers=A).status_code == 409


def test_done_mirror_shows_no_line(client, db_path):
    hu, _ = _approved_pair(db_path)
    conn = _db(db_path)
    request_id = queue_request(
        conn, 1, "cv_mirror", at=NOW, input=b"[]", source_cv_id=hu
    )
    finish_request(conn, request_id, "done", at=NOW)
    conn.commit()
    kinds = [r["kind"] for r in client.get("/api/cv", headers=A).json()["requests"]]
    assert "cv_mirror" not in kinds


def _refused_mirror(db_path: Path, hu: int, error: str = "cv.error.cap") -> int:
    conn = _db(db_path)
    request_id = queue_request(
        conn, 1, "cv_mirror", at=NOW, input=b"[]", source_cv_id=hu
    )
    finish_request(
        conn,
        request_id,
        "refused" if error == "cv.error.cap" else "failed",
        at=NOW,
        error=error,
    )
    conn.commit()
    conn.close()
    return request_id


def _mirror_lines(client) -> list[dict]:
    return [
        r
        for r in client.get("/api/cv", headers=A).json()["requests"]
        if r["kind"] == "cv_mirror"
    ]


def test_retry_sends_every_unsent_failure(client, db_path):
    # I2: three saves over the cap, one Retry: all three go again.
    hu, _ = _approved_pair(db_path)
    first = [_refused_mirror(db_path, hu) for _ in range(3)]
    assert client.post("/api/cv/mirror/retry", json={}, headers=A).status_code == 200
    conn = _db(db_path)
    queued = conn.execute(
        "SELECT COUNT(*) FROM ai_requests WHERE kind = 'cv_mirror' AND status = 'queued'"
    ).fetchone()[0]
    assert queued == 3
    assert all(request_input(conn, i) is None for i in first)  # sent on, not twice


def test_an_older_failure_still_shows_after_a_newer_mirror_lands(client, db_path):
    hu, _ = _approved_pair(db_path)
    _refused_mirror(db_path, hu)
    conn = _db(db_path)
    done = queue_request(conn, 1, "cv_mirror", at=NOW, input=b"[]", source_cv_id=hu)
    finish_request(conn, done, "done", at=NOW)
    conn.commit()
    [line] = _mirror_lines(client)
    assert line["status"] == "refused" and line["retry"] is True


def test_a_failure_retry_cannot_fix_offers_no_retry(client, db_path):
    # I3: contact details in the text: Retry would fail the same way.
    hu, _ = _approved_pair(db_path)
    _refused_mirror(db_path, hu, error="cv.error.mirror_contact")
    [line] = _mirror_lines(client)
    assert line["retry"] is False
    assert "contact" in line["message"]


def test_state_notes_why_edits_stay_in_one_language(client, db_path):
    _approved_pair(db_path)
    conn = _db(db_path)
    save_draft(
        conn,
        1,
        language="en",
        origin="translation",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    conn.commit()
    notes = client.get("/api/cv", headers=A).json()["notes"]
    assert notes and "English" in notes[0]


def test_cv_view_has_portfolio_section(client, db_path):
    # 2026-11-11: the new section on the Master CV page and in the app's view.
    _draft(db_path)
    [shown] = client.get("/api/cv/view", headers=A).json()["cvs"]
    portfolio = next(s for s in shown["sections"] if s["name"] == "portfolio")
    assert portfolio["title"] == "Portfolio & links"
    item = portfolio["items"][0]
    assert item["title"] == sample_cv().portfolio[0].name
    assert item["subtitle"] == "example.hu/minta"
    labels = {f["path"]: f["label"] for f in item["fields"]}
    assert labels["portfolio[0].url"] == "Link (web address)"


def test_add_portfolio_item_refuses_bad_link(client, db_path):
    hu, _ = _approved_pair(db_path)
    body = {
        "section": "portfolio",
        "values": {"name": "Galéria", "url": "javascript:x", "description": ""},
    }
    response = client.post(f"/api/cv/{hu}/add", json=body, headers=A)
    assert response.status_code == 422
    assert "Link" in response.json()["detail"]


def test_add_portfolio_item_in_both(client, db_path):
    hu, en = _approved_pair(db_path)
    body = {
        "section": "portfolio",
        "values": {"name": "Galéria", "url": "example.hu/galeria", "description": ""},
    }
    response = client.post(f"/api/cv/{hu}/add", json=body, headers=A)
    assert response.status_code == 200
    other = get_cv(_db(db_path), 1, en)
    assert other is not None and other.cv.portfolio[-1].url == "example.hu/galeria"


# ---- The web's CV in one language (iPhone design, Part 3 step 4) ------------------


def _one(node, css: str) -> Tag:
    """The one element `css` finds; the test fails if there is none."""
    found = node.select_one(css)
    assert found is not None, css
    return found


def _get(client: TestClient, url: str, **kwargs) -> BeautifulSoup:
    response = client.get(url, headers={LOGIN_HEADER: "a@example.com"}, **kwargs)
    assert response.status_code == 200
    return BeautifulSoup(response.text, "html.parser")


def _only_en(db_path: Path) -> int:
    conn = _db(db_path)
    cv_id = save_draft(
        conn,
        1,
        language="en",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(conn, 1, cv_id, at=NOW)
    conn.commit()
    conn.close()
    return cv_id


def test_cv_page_shows_one_language_with_a_switch(client, db_path):
    hu, _ = _approved_pair(db_path)
    page = _get(client, "/cv")
    assert [s["data-cv"] for s in page.select("[data-cv]")] == [str(hu)]
    links = page.select(".jf-switch a")
    assert [a["href"] for a in links] == ["/cv?language=hu", "/cv?language=en"]
    assert links[0].has_attr("aria-current") and not links[1].has_attr("aria-current")


def test_cv_page_language_from_query_then_cookie(client, db_path):
    hu, en = _approved_pair(db_path)
    assert _one(_get(client, "/cv?language=en"), "[data-cv]")["data-cv"] == str(en)
    assert client.cookies.get("jf_cv_language") == "en"  # the switch is remembered
    assert _one(_get(client, "/cv"), "[data-cv]")["data-cv"] == str(en)
    assert _one(_get(client, "/cv?language=hu"), "[data-cv]")["data-cv"] == str(hu)


def test_cv_page_unknown_language_falls_back(client, db_path):
    en = _only_en(db_path)
    page = _get(client, "/cv?language=hu")
    assert _one(page, "[data-cv]")["data-cv"] == str(en)
    assert page.select_one(".jf-switch") is None


def test_cv_sections_closed_with_counts(client, db_path):
    long_goal = "Rendszergazda szeretnék lenni egy nagy cégnél, ahol tanulhatok."
    _draft(db_path, cv=sample_cv().model_copy(update={"goal": long_goal}))
    page = _get(client, "/cv")
    sections = {d["data-section"]: d for d in page.select("details.cv-section")}
    assert not any(d.has_attr("open") for d in sections.values())
    line = _one(sections["experience"], ".cv-section__line").text.strip()
    assert line == "2 jobs"
    goal = _one(sections["goal"], ".cv-section__line").text.strip()
    assert goal == long_goal[:39] + "…"


def test_cv_page_opens_the_asked_section(client, db_path):
    _approved_pair(db_path)
    page = _get(client, "/cv?open=experience")
    opened = [d["data-section"] for d in page.select("details.cv-section[open]")]
    assert opened == ["experience"]


def test_cv_item_rows_have_edit_links(client, db_path):
    hu, _ = _approved_pair(db_path)
    page = _get(client, "/cv")
    job = _one(page, "details[data-section=experience] .cv-row")
    assert "Helpdesk munkatárs – Példa Kft." in job.text
    assert "2023-03 – now" in job.text
    assert _one(job, "a")["href"] == f"/cv/{hu}/edit?item=experience[0]"
    add = _one(page, "details[data-section=skills] a.cv-add")
    assert add["href"] == f"/cv/{hu}/edit?section=skills"
    contact = _one(page, "details[data-section=contact] .cv-row a")
    assert contact["href"] == f"/cv/{hu}/edit?item=contact"
    assert page.select_one("details[data-section=goal] a.cv-add") is None


def test_cv_page_flags_a_section(client, db_path):
    _draft(db_path, unsure=["skills[0].level"])
    page = _get(client, "/cv")
    _one(page, "details[data-section=skills] .cv-section__flag")
    assert page.select_one("details[data-section=education] .cv-section__flag") is None


def test_cv_page_mirror_retry_button(client, db_path):
    hu, _ = _approved_pair(db_path)
    _refused_mirror(db_path, hu)
    page = _get(client, "/cv")
    _one(page, "[data-mirror-retry]")


def test_cv_page_shows_the_notes(client, db_path):
    _approved_pair(db_path)
    conn = _db(db_path)
    save_draft(
        conn,
        1,
        language="en",
        origin="translation",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    conn.commit()
    assert "English draft" in _one(_get(client, "/cv"), ".cv-note").text


def test_cv_page_speaks_hungarian(client, db_path):
    _approved_pair(db_path)
    conn = _db(db_path)
    set_language(conn, 1, "hu")
    conn.commit()
    page = _get(client, "/cv")
    line = _one(page, "details[data-section=experience] .cv-section__line")
    assert line.text.strip() == "2 munkahely"
    assert "Szerkesztés" in _one(page, ".cv-row a").text


# ---- An item on its own page -------------------------------------------------------


def test_edit_page_shows_every_field_of_the_item(client, db_path):
    hu, _ = _approved_pair(db_path)
    page = _get(client, f"/cv/{hu}/edit?item=experience[0]")
    root = _one(page, "[data-edit]")
    assert (root["data-kind"], root["data-item"]) == ("list", "experience[0]")
    assert _one(page, "input[data-path=title]")["value"] == "Helpdesk munkatárs"
    assert _one(page, "input[data-path=employer]")["value"] == "Példa Kft."
    assert _one(page, "input[type=checkbox][data-path=current]").has_attr("checked")
    tasks = _one(page, "textarea[data-path=tasks]")
    assert tasks.text == "Felhasználókat támogattam\nGépeket telepítettem"
    assert _one(page, "[data-save]") and _one(page, "[data-remove]")
    back = "/cv?language=hu&open=experience"
    assert _one(page, "a[data-cancel]")["href"] == back
    assert root["data-back"] == back


def test_edit_page_for_add_is_empty_without_remove(client, db_path):
    hu, _ = _approved_pair(db_path)
    page = _get(client, f"/cv/{hu}/edit?section=skills")
    root = _one(page, "[data-edit]")
    assert (root["data-kind"], root["data-section"]) == ("add", "skills")
    assert _one(page, "input[data-path=name]")["value"] == ""
    assert _one(page, "select[data-path=level]")
    assert page.select_one("[data-remove]") is None


def test_edit_page_contact_has_no_remove(client, db_path):
    hu, _ = _approved_pair(db_path)
    page = _get(client, f"/cv/{hu}/edit?item=contact")
    root = _one(page, "[data-edit]")
    assert root["data-kind"] == "record"
    assert (
        _one(page, "input[data-path='contact.email']")["value"] == "teszt@example.com"
    )
    assert page.select_one("[data-remove]") is None


@pytest.mark.parametrize(
    "query",
    [
        "item=experience[9]",
        "item=skills",
        "section=contact",
        "section=nope",
        "item=nope",
        "",
        "item=contact&section=skills",
    ],
)
def test_edit_page_404s(client, db_path, query):
    hu, _ = _approved_pair(db_path)
    response = client.get(f"/cv/{hu}/edit?{query}", headers=A)
    assert response.status_code == 404


def test_edit_page_404s_for_another_account(client, db_path):
    hu, _ = _approved_pair(db_path)
    response = client.get(f"/cv/{hu}/edit?item=contact", headers=B)
    assert response.status_code == 404
    assert "Teszt Elek" not in response.text


def test_save_item_level_back_to_none(client, db_path):
    # The edit page sends "" when a level goes back to "—".
    hu, _ = _approved_pair(db_path)
    body = {"item": "skills[0]", "values": {"level": ""}}
    response = client.post(f"/api/cv/{hu}/item", json=body, headers=A)
    assert response.status_code == 200, response.text
    assert response.json()["cv"]["skills"][0]["level"] in (None, "")


def test_me_has_the_crop_dialog(client):
    page = BeautifulSoup(client.get("/me", headers=A).text, "html.parser")
    dialog = page.select_one("dialog.photo-crop")
    assert dialog is not None
    assert dialog.select_one("canvas") is not None
    assert "Drag and pinch" in dialog.text
    buttons = [b.get_text(strip=True) for b in dialog.select("button")]
    assert "Use photo" in buttons
    assert "Cancel" in buttons
