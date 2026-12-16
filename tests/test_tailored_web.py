"""The web side of the tailored CV: the trigger on a like, Make CV, Saved, the setting."""

import base64
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from factories import sample_contact, sample_cv, sample_png, sample_tailored
from fastapi.testclient import TestClient
from test_web import JSON, ME, make_db, web_settings

from job_finder.cv.photo import MAX_PHOTO_BYTES
from job_finder.db import open_db
from job_finder.db.accounts import add_account, set_language, set_photo
from job_finder.db.cv import approve, save_draft
from job_finder.db.requests import (
    AiRequest,
    finish_request,
    latest_for_decisions,
    open_request_for,
    queue_request,
)
from job_finder.db.tailored import (
    StoredTailored,
    get_tailored,
    save_tailored,
    set_status,
)
from job_finder.web.app import create_app
from job_finder.web.strings import t
from job_finder.web.tailored import (
    ERROR_KEYS,
    error_text,
    pdf_filename,
    shorten,
    tailored_stage,
)

NOW = datetime(2026, 10, 28, 9, 0).astimezone()
OTHER = {"Tailscale-User-Login": "b@example.com", "Content-Type": "application/json"}


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    titles = [f"Rendszergazda {n}" for n in range(1, 10)]
    make_db(path, *titles)
    conn = open_db(path)
    add_account(conn, "b", login="b@example.com")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def _db(db_path: Path):
    return open_db(db_path)


def _master(db_path: Path, profile_id: int = 1) -> None:
    conn = _db(db_path)
    cv_id = save_draft(
        conn,
        profile_id,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(conn, profile_id, cv_id, at=NOW)
    conn.commit()
    conn.close()


def _swipe(client: TestClient, posting_id: int, swipe: str = "like") -> int:
    response = client.post(
        "/decisions", json={"posting_id": posting_id, "swipe": swipe}, headers=JSON
    )
    assert response.status_code == 200, response.text
    return response.json()["decision_id"]


def _requests(db_path: Path) -> list[tuple[str, int | None]]:
    conn = _db(db_path)
    rows = conn.execute("SELECT kind, decision_id FROM ai_requests ORDER BY id")
    out = [(r[0], r[1]) for r in rows]
    conn.close()
    return out


def test_like_queues_tailor(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    assert _requests(db_path) == [("cv_tailor", decision)]


def test_like_with_setting_off_queues_nothing(client, db_path):
    _master(db_path)
    conn = _db(db_path)
    conn.execute("UPDATE profiles SET cv_after_like = 0 WHERE id = 1")
    conn.commit()
    conn.close()
    _swipe(client, 1)
    assert _requests(db_path) == []


def test_like_without_master_queues_nothing(client, db_path):
    _swipe(client, 1)
    assert _requests(db_path) == []


def test_pass_queues_nothing(client, db_path):
    _master(db_path)
    _swipe(client, 1, "pass")
    assert _requests(db_path) == []


def test_undo_removes_request(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    response = client.post(f"/decisions/{decision}/undo", json={}, headers=JSON)
    assert response.status_code == 200
    assert _requests(db_path) == []


def test_make_cv_queues_and_busy_409(client, db_path):
    decision = _swipe(client, 1)
    response = client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    assert response.status_code == 200
    assert response.json()["stage"] == "queued"
    assert _requests(db_path) == [("cv_tailor", decision)]
    again = client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    assert again.status_code == 409
    assert "A CV is being read" in again.json()["detail"]
    assert len(_requests(db_path)) == 1


def test_make_cv_again_after_failure(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    conn = _db(db_path)
    request = open_request_for(conn, 1, decision)
    assert request is not None
    finish_request(conn, request.id, "failed", at=NOW, error="cv.error.ai_down")
    conn.commit()
    conn.close()
    response = client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    assert response.status_code == 200
    assert len(_requests(db_path)) == 2


def test_make_cv_other_account_404(client, db_path):
    decision = _swipe(client, 1)
    response = client.post(f"/api/decisions/{decision}/cv", json={}, headers=OTHER)
    assert response.status_code == 404
    assert _requests(db_path) == []


def test_make_cv_on_a_pass_404(client, db_path):
    decision = _swipe(client, 1, "pass")
    response = client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    assert response.status_code == 404


def _stored(db_path: Path, decision: int, status: str = "draft") -> int:
    conn = _db(db_path)
    tailored_id = save_tailored(
        conn,
        1,
        decision,
        master_cv_id=None,
        language="hu",
        section_set="default",
        cv=sample_tailored(),
        problems=[],
        pdf=b"%PDF-1.4 tailored",
        pages=1,
        at=NOW,
    )
    if status != "draft":
        set_status(conn, tailored_id, status, at=NOW)  # type: ignore[arg-type]
    conn.commit()
    conn.close()
    return tailored_id


def test_applied_sends_and_drops_pdf(client, db_path):
    decision = _swipe(client, 1)
    _stored(db_path, decision, "approved")
    response = client.post(f"/decisions/{decision}/applied", json={}, headers=JSON)
    assert response.status_code == 200
    conn = _db(db_path)
    stored = get_tailored(conn, 1, 1)
    assert stored is not None and stored.status == "sent"
    assert conn.execute("SELECT pdf FROM tailored_cvs").fetchone()[0] is None
    conn.close()
    # A sent CV cannot be made again.
    again = client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    assert again.status_code == 409
    assert "kept as it was sent" in again.json()["detail"]


def test_applied_removes_an_unapproved_draft(client, db_path):
    decision = _swipe(client, 1)
    _stored(db_path, decision)
    client.post(f"/decisions/{decision}/applied", json={}, headers=JSON)
    conn = _db(db_path)
    assert conn.execute("SELECT count(*) FROM tailored_cvs").fetchone()[0] == 0
    conn.close()


def test_setting_toggle(client, db_path):
    response = client.post("/api/settings", json={"cv_after_like": False}, headers=JSON)
    assert response.status_code == 200
    assert response.json() == {
        "cv_after_like": False,
        "pay_period": "month",
        "language": "en",
        "apply_salary": "",
        "apply_start": "",
        "apply_sign_off": "",
        "apply_salary_mode": "suggest",
        "apply_start_mode": "text",
        "apply_start_weeks": 2,
        "apply_start_date": None,
        "auto_approve_cv": False,
    }
    conn = _db(db_path)
    assert (
        conn.execute("SELECT cv_after_like FROM profiles WHERE id = 1").fetchone()[0]
        == 0
    )
    assert (
        conn.execute("SELECT cv_after_like FROM profiles WHERE id = 2").fetchone()[0]
        == 1
    )
    conn.close()
    me = client.get("/settings", headers=ME)
    soup = BeautifulSoup(me.text, "html.parser")
    pressed = soup.select('[data-cv-after-like][aria-pressed="true"]')
    assert [b["data-cv-after-like"] for b in pressed] == ["false"]
    on = client.post("/api/settings", json={"cv_after_like": True}, headers=JSON)
    assert on.json()["cv_after_like"] is True


def test_saved_shows_stages(client, db_path):
    ids = [_swipe(client, n) for n in range(1, 9)]
    none, queued, working, failed, refused, draft, approved, sent = ids
    conn = _db(db_path)
    queue_request(conn, 1, "cv_tailor", at=NOW, decision_id=queued)
    running = queue_request(conn, 1, "cv_tailor", at=NOW, decision_id=working)
    conn.execute("UPDATE ai_requests SET status = 'running' WHERE id = ?", (running,))
    bad = queue_request(conn, 1, "cv_tailor", at=NOW, decision_id=failed)
    finish_request(conn, bad, "failed", at=NOW, error="cv.error.ad_short")
    capped = queue_request(conn, 1, "cv_tailor", at=NOW, decision_id=refused)
    finish_request(conn, capped, "refused", at=NOW, error="cv.error.cap")
    conn.commit()
    conn.close()
    for decision, status in ((draft, "draft"), (approved, "approved"), (sent, "sent")):
        _stored(db_path, decision, status)
    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")
    stages = {
        int(str(row["data-decision"])): str(row["data-cv-stage"])
        for row in soup.select("[data-cv-stage]")
    }
    assert stages == {
        none: "none",
        queued: "queued",
        working: "working",
        failed: "failed",
        refused: "refused",
        draft: "draft",
        approved: "approved",
        sent: "sent",
    }
    text = soup.get_text(" ")
    assert "Make CV" in text
    assert "Writing your CV" in text
    assert "The ad is too short to write a CV from." in text
    assert "AI budget" in text
    assert "Try again" in text
    # One status and one button per row, as Android's (2026-11-19).
    assert "CV ready to check" in text and "Check CV" in text
    assert "CV approved" in text
    assert "No CV yet" in text
    assert soup.select_one(f'a[href="/cv/tailored/{_tid(db_path, draft)}"]')
    for done in (approved, sent):
        view = soup.select_one(f'a[href="/cv/tailored/{_tid(db_path, done)}"]')
        assert view is not None and view.get_text(strip=True) == "View CV"
    assert not soup.select('a[href$="/pdf"]')
    # only a CV that is being written makes the page poll
    assert soup.select_one("[data-cv-poll]") is not None


def test_saved_row_has_one_button_and_the_rest_under_more(client, db_path):
    # The tidier row (2026-11-19, as Android's): the next step is the one button; Mark
    # applied, View CV, Edit and Remove go under ⋮. With an approved CV the one button
    # is Apply (docs/plan-one-tap-apply.md), and Mark applied stays under ⋮.
    none, approved = (_swipe(client, n) for n in (1, 2))
    _stored(db_path, approved, "approved")
    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")

    def row(decision: int):
        found = soup.select_one(f'[data-decision="{decision}"]')
        assert found is not None
        return found

    actions = row(none).select_one(".saved-row__actions")
    assert actions is not None
    main = actions.find(recursive=False)
    assert main is not None and main.get("data-make-cv") == str(none)
    assert row(none).select_one(f'.saved-more__menu [data-applied="{none}"]')

    actions = row(approved).select_one(".saved-row__actions")
    assert actions is not None
    main = actions.find(recursive=False)
    assert main is not None and main.get("href") == f"/apply/{approved}"
    view = row(approved).select_one(".saved-more__menu a")
    assert view is not None and view.get_text(strip=True) == "View CV"
    assert row(approved).select_one(f'.saved-more__menu [data-applied="{approved}"]')


def _tid(db_path: Path, decision: int) -> int:
    conn = _db(db_path)
    row = conn.execute(
        "SELECT id FROM tailored_cvs WHERE decision_id = ?", (decision,)
    ).fetchone()
    conn.close()
    return row[0]


def test_saved_polls_only_while_writing(client, db_path):
    decision = _swipe(client, 1)
    _stored(db_path, decision)
    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")
    assert soup.select_one("[data-cv-poll]") is None


def test_api_tailored_lists_stages(client, db_path):
    decision = _swipe(client, 1)
    queue = client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    assert queue.status_code == 200
    listed = client.get("/api/tailored", headers=ME).json()
    assert [(s["decision_id"], s["stage"]) for s in listed] == [(decision, "queued")]
    assert client.get("/api/tailored", headers=OTHER).json() == []


# --- tailored_stage ----------------------------------------------------------------


def _request(status: str, error: str | None = None) -> AiRequest:
    return AiRequest(
        id=1,
        profile_id=1,
        kind="cv_tailor",
        status=status,  # type: ignore[arg-type]
        input_name=None,
        source_cv_id=None,
        result_cv_id=None,
        decision_id=5,
        tailored_id=None,
        error=error,
        created_at="2026-10-28T09:00:00+00:00",
    )


def _row(status: str) -> StoredTailored:
    return StoredTailored(
        id=3,
        profile_id=1,
        decision_id=5,
        master_cv_id=None,
        language="hu",
        section_set="default",
        status=status,  # type: ignore[arg-type]
        cv=sample_tailored(),
        confirmed=[],
        problems=[],
        pages=1,
        has_pdf=True,
        pdf_size=1234,
        created_at="2026-10-28T09:00:00+00:00",
        approved_at=None,
        sent_at=None,
    )


def test_stage_rules():
    assert tailored_stage(None, None, decision_id=5).stage == "none"
    assert tailored_stage(_request("queued"), None).stage == "queued"
    assert tailored_stage(_request("running"), None).stage == "working"
    failed = tailored_stage(_request("failed", "cv.error.ai_down"), None)
    assert (failed.stage, failed.error) == ("failed", "cv.error.ai_down")
    assert tailored_stage(_request("refused", "cv.error.cap"), None).stage == "refused"
    assert tailored_stage(_request("done"), None).stage == "none"
    # the stored row wins over an older finished request
    assert tailored_stage(_request("failed", "x"), _row("draft")).stage == "draft"
    assert tailored_stage(_request("done"), _row("approved")).tailored_id == 3
    for status in ("draft", "rendering", "approved", "sent"):
        assert tailored_stage(None, _row(status)).stage == status
    # an open request wins over both
    assert tailored_stage(_request("running"), _row("draft")).stage == "working"
    assert tailored_stage(_request("queued"), _row("sent")).stage == "queued"


def test_latest_for_decisions_is_used(client, db_path):
    decision = _swipe(client, 1)
    client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    conn = _db(db_path)
    assert list(latest_for_decisions(conn, 1)) == [decision]
    conn.close()


def test_make_cv_on_an_applied_like_without_cv_409(client, db_path):
    decision = _swipe(client, 1)
    client.post(f"/decisions/{decision}/applied", json={}, headers=JSON)
    response = client.post(f"/api/decisions/{decision}/cv", json={}, headers=JSON)
    assert response.status_code == 409
    assert "kept as it was sent" in response.json()["detail"]
    assert _requests(db_path) == []


def test_error_text_resolves_every_key_and_falls_back(db_path):
    conn = _db(db_path)
    for key in ERROR_KEYS:
        assert error_text(conn, key, cap=5.0, now=NOW)
    assert error_text(conn, "cv.error.nonsense", cap=5.0, now=NOW) == t(
        "cv.error.unexpected"
    )
    conn.close()


# --- the check screen ----------------------------------------------------------------


def _check_setup(db_path: Path, client: TestClient, status: str = "draft", *, pdf=True):
    """A master CV, a liked job and its tailored CV; returns (decision, tailored id)."""
    _master(db_path)
    decision = _swipe(client, 1)
    tailored_id = _stored(db_path, decision)
    conn = _db(db_path)
    if not pdf:
        conn.execute("UPDATE tailored_cvs SET pdf = NULL, pages = NULL")
    if status != "draft":
        set_status(conn, tailored_id, status, at=NOW)  # type: ignore[arg-type]
    conn.commit()
    conn.close()
    return decision, tailored_id


def _confirm_all(client: TestClient, tid: int) -> dict:
    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    for mark in out["marks"]:
        if mark["zone"] == "yellow":
            client.post(
                f"/api/tailored/{tid}/confirm",
                json={"path": mark["path"]},
                headers=JSON,
            )
    return client.get(f"/api/tailored/{tid}", headers=ME).json()


def _fix_reds(client: TestClient, tid: int) -> dict:
    """Remove the skill that has no source (the sample's one red mark)."""
    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    for mark in out["marks"]:
        if mark["zone"] == "red" and mark["reason"] == "cv.mark.no_source":
            client.post(
                f"/api/tailored/{tid}/remove", json={"path": mark["path"]}, headers=JSON
            )
    return _confirm_all(client, tid)


def test_page_renders_marks(client, db_path):
    _, tid = _check_setup(db_path, client)
    response = client.get(f"/cv/tailored/{tid}", headers=ME)
    assert response.status_code == 200
    soup = BeautifulSoup(response.text, "html.parser")
    assert soup.select(".tmark--red")
    assert soup.select(".tmark--yellow")
    assert "Confirm" in soup.get_text(" ")
    approve = soup.select_one("[data-approve]")
    assert approve is not None and approve.has_attr("disabled")
    assert soup.select_one("button[data-edit='summary']")
    assert soup.select_one("button[data-edit='experience[0].bullets']")
    assert "Rendszergazda 1" in soup.get_text(" ")  # the job's title


def test_api_marks_and_can_approve(client, db_path):
    _, tid = _check_setup(db_path, client)
    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    assert out["status"] == "draft"
    assert out["can_approve"] is False
    assert {m["reason"] for m in out["marks"]} >= {
        "cv.mark.no_source",
        "cv.mark.stretch",
    }
    assert out["language"] == "hu"
    assert out["section_set"] == "default"


def test_edit_new_number_is_red(client, db_path):
    _, tid = _check_setup(db_path, client)
    response = client.post(
        f"/api/tailored/{tid}/field",
        json={"path": "experience[0].bullets", "value": ["Cut costs by 40%"]},
        headers=JSON,
    )
    assert response.status_code == 200
    out = response.json()
    claim = [
        m
        for m in out["marks"]
        if m["path"] == "experience[0].bullets" and m["reason"] == "cv.mark.new_claim"
    ]
    assert claim and "40" in claim[0]["detail"] and claim[0]["zone"] == "red"
    assert out["can_approve"] is False


def test_edit_clears_the_pdf(client, db_path):
    _, tid = _check_setup(db_path, client)
    client.post(
        f"/api/tailored/{tid}/field",
        json={"path": "summary", "value": "Új összefoglaló"},
        headers=JSON,
    )
    conn = _db(db_path)
    stored = get_tailored(conn, 1, tid)
    conn.close()
    assert stored is not None and not stored.has_pdf


def test_edit_fact_path_422(client, db_path):
    _, tid = _check_setup(db_path, client)
    response = client.post(
        f"/api/tailored/{tid}/field",
        json={"path": "experience[0].title", "value": "Boss"},
        headers=JSON,
    )
    assert response.status_code == 422
    assert response.json()["detail"] == t("cv.error.fact_field")
    removed = client.post(
        f"/api/tailored/{tid}/remove", json={"path": "stretches[0]"}, headers=JSON
    )
    assert removed.status_code == 422


def test_confirm_needs_a_yellow_mark(client, db_path):
    _, tid = _check_setup(db_path, client)
    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    red = next(m for m in out["marks"] if m["zone"] == "red")
    response = client.post(
        f"/api/tailored/{tid}/confirm", json={"path": red["path"]}, headers=JSON
    )
    assert response.status_code == 422
    nothing = client.post(
        f"/api/tailored/{tid}/confirm", json={"path": "summary"}, headers=JSON
    )
    assert nothing.status_code == 422


def test_live_rule_problem_after_edit(client, db_path):
    _, tid = _check_setup(db_path, client)
    response = client.post(
        f"/api/tailored/{tid}/field",
        json={"path": "summary", "value": "I am a team player"},
        headers=JSON,
    )
    assert any(p.startswith("cv.problem.banned") for p in response.json()["problems"])


def test_confirm_yellow_then_approve(client, db_path):
    _, tid = _check_setup(db_path, client, pdf=False)
    out = _fix_reds(client, tid)
    assert out["can_approve"] is True, out
    response = client.post(f"/api/tailored/{tid}/approve", json={}, headers=JSON)
    assert response.status_code == 200
    assert response.json()["status"] == "rendering"
    conn = _db(db_path)
    renders = conn.execute(
        "SELECT tailored_id, status FROM ai_requests WHERE kind = 'cv_render'"
    ).fetchall()
    conn.close()
    assert [(r[0], r[1]) for r in renders] == [(tid, "queued")]
    # a second tap is refused: it is not a draft any more
    again = client.post(f"/api/tailored/{tid}/approve", json={}, headers=JSON)
    assert again.status_code == 409


def test_approve_with_fresh_pdf_is_immediate(client, db_path):
    _, tid = _check_setup(db_path, client)
    # confirm and remove would clear the PDF, so give it back afterwards
    out = _fix_reds(client, tid)
    assert out["can_approve"]
    conn = _db(db_path)
    conn.execute("UPDATE tailored_cvs SET pdf = x'25504446', pages = 1")
    conn.commit()
    conn.close()
    response = client.post(f"/api/tailored/{tid}/approve", json={}, headers=JSON)
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    conn = _db(db_path)
    assert (
        conn.execute(
            "SELECT count(*) FROM ai_requests WHERE kind = 'cv_render'"
        ).fetchone()[0]
        == 0
    )
    stored = get_tailored(conn, 1, tid)
    conn.close()
    assert stored is not None and stored.approved_at


def test_approve_too_many_pages_renders(client, db_path):
    _, tid = _check_setup(db_path, client)
    _fix_reds(client, tid)
    conn = _db(db_path)
    conn.execute("UPDATE tailored_cvs SET pdf = x'25504446', pages = 9")
    conn.commit()
    conn.close()
    response = client.post(f"/api/tailored/{tid}/approve", json={}, headers=JSON)
    assert response.json()["status"] == "rendering"


def test_approve_blocked_409(client, db_path):
    _, tid = _check_setup(db_path, client)
    response = client.post(f"/api/tailored/{tid}/approve", json={}, headers=JSON)
    assert response.status_code == 409
    assert response.json()["detail"] == t("cv.error.not_ready")
    conn = _db(db_path)
    assert (
        conn.execute("SELECT count(*) FROM ai_requests").fetchone()[0] == 1
    )  # the tailor
    conn.close()


def test_stored_render_problem_does_not_block_approval(client, db_path):
    _, tid = _check_setup(db_path, client, pdf=False)
    _fix_reds(client, tid)
    conn = _db(db_path)
    set_status(conn, tid, "draft", at=NOW, problems=["cv.problem.render_failed"])
    conn.commit()
    conn.close()
    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    assert "cv.problem.render_failed" in out["problems"]
    assert out["can_approve"] is True


def test_pdf_only_when_approved(client, db_path):
    _, tid = _check_setup(db_path, client)
    assert client.get(f"/cv/tailored/{tid}/pdf", headers=ME).status_code == 404
    conn = _db(db_path)
    set_status(conn, tid, "approved", at=NOW)
    conn.execute("UPDATE postings SET company = 'Éva & \"Fiai\" Kft.'")
    conn.commit()
    conn.close()
    response = client.get(f"/cv/tailored/{tid}/pdf", headers=ME)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    disposition = response.headers["content-disposition"]
    assert disposition == 'inline; filename="Rendszergazda 1 - Eva & Fiai Kft.pdf"'
    assert response.content.startswith(b"%PDF")


def test_other_account_404(client, db_path):
    _, tid = _check_setup(db_path, client)
    conn = _db(db_path)
    set_status(conn, tid, "approved", at=NOW)
    conn.commit()
    conn.close()
    body = {"path": "summary", "value": "x"}
    for method, url, payload in [
        ("get", f"/cv/tailored/{tid}", None),
        ("get", f"/api/tailored/{tid}", None),
        ("post", f"/api/tailored/{tid}/field", body),
        ("post", f"/api/tailored/{tid}/remove", {"path": "skills[0]"}),
        ("post", f"/api/tailored/{tid}/confirm", {"path": "skills[0]"}),
        ("post", f"/api/tailored/{tid}/approve", {}),
        ("get", f"/cv/tailored/{tid}/pdf", None),
    ]:
        if method == "get":
            response = client.get(url, headers=OTHER)
        else:
            response = client.post(url, json=payload, headers=OTHER)
        assert response.status_code == 404, url
    page = client.get(f"/cv/tailored/{tid}", headers=OTHER)
    assert "This CV is gone" in page.text
    assert client.get("/cv/tailored/999", headers=ME).status_code == 404


def test_master_gone_blocks(client, db_path):
    _, tid = _check_setup(db_path, client)
    _fix_reds(client, tid)
    conn = _db(db_path)
    conn.execute("DELETE FROM master_cvs")
    conn.commit()
    conn.close()
    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    assert "cv.problem.master_gone" in out["problems"]
    assert out["can_approve"] is False
    page = client.get(f"/cv/tailored/{tid}", headers=ME)
    assert page.status_code == 200
    assert "master CV" in page.text
    response = client.post(f"/api/tailored/{tid}/approve", json={}, headers=JSON)
    assert response.status_code == 409


def test_approved_is_read_only(client, db_path):
    _, tid = _check_setup(db_path, client, "approved")
    for url, body in [
        (f"/api/tailored/{tid}/field", {"path": "summary", "value": "x"}),
        (f"/api/tailored/{tid}/remove", {"path": "skills[0]"}),
        (f"/api/tailored/{tid}/confirm", {"path": "skills[1]"}),
        (f"/api/tailored/{tid}/approve", {}),
    ]:
        assert client.post(url, json=body, headers=JSON).status_code == 409, url
    soup = BeautifulSoup(
        client.get(f"/cv/tailored/{tid}", headers=ME).text, "html.parser"
    )
    assert not soup.select("textarea, input[type=text]")
    assert soup.select_one(f"a[href='/cv/tailored/{tid}/pdf']")


def test_rendering_page_polls(client, db_path):
    _, tid = _check_setup(db_path, client, "rendering")
    soup = BeautifulSoup(
        client.get(f"/cv/tailored/{tid}", headers=ME).text, "html.parser"
    )
    assert soup.select_one("[data-waiting]")


def test_edit_unconfirms_a_stretch_under_the_field(client, db_path):
    _, tid = _check_setup(db_path, client)
    out = _fix_reds(client, tid)
    assert out["can_approve"] is True
    assert "experience[0].bullets[1]" in out["confirmed"]
    edited = client.post(
        f"/api/tailored/{tid}/field",
        json={
            "path": "experience[0].bullets",
            "value": ["Felhasználókat támogattam", "Gépek kezelése"],
        },
        headers=JSON,
    ).json()
    assert edited["can_approve"] is False
    stretch = next(m for m in edited["marks"] if m["reason"] == "cv.mark.stretch")
    assert stretch["confirmed"] is False


def test_yellow_marks_say_what_they_mean(client, db_path):
    _, tid = _check_setup(db_path, client)
    client.post(
        f"/api/tailored/{tid}/field",
        json={"path": "experience[0].bullets", "value": ["Vezette a csapatot"]},
        headers=JSON,
    )
    client.post(
        f"/api/tailored/{tid}/field",
        json={"path": "skills[1].name", "value": "Biztonsági naplóelemzés"},
        headers=JSON,
    )
    marks = client.get(f"/api/tailored/{tid}", headers=ME).json()["marks"]
    kinds = {m["reason"] for m in marks}
    assert "cv.mark.raised_level" in kinds and "cv.mark.broader_name" in kinds
    soup = BeautifulSoup(
        client.get(f"/cv/tailored/{tid}", headers=ME).text, "html.parser"
    )
    by_kind = {
        el["data-kind"]: [n.get_text(" ", strip=True) for n in el.select(".tmark__was")]
        for el in soup.select(".tmark--yellow[data-kind]")
    }
    raised = by_kind["cv.mark.raised_level"]
    assert len(raised) == 1 and raised[0].startswith("new: ")
    assert "vezette" in raised[0].casefold()
    broader = by_kind["cv.mark.broader_name"]
    assert any(n.startswith("for: ") for n in broader)
    assert any(n.startswith("new: Biztons") for n in broader)
    assert not any(n.startswith("was:") for n in raised + broader)


def test_stretch_says_was(client, db_path):
    _, tid = _check_setup(db_path, client)
    soup = BeautifulSoup(
        client.get(f"/cv/tailored/{tid}", headers=ME).text, "html.parser"
    )
    stretch = soup.select_one(".tmark[data-kind='cv.mark.stretch'] .tmark__was")
    assert stretch is not None
    assert stretch.get_text(" ", strip=True) == "was: Gépek kezelése"


def test_red_and_yellow_on_one_field_both_shown(client, db_path):
    # Review I1: a lead word and a new tool in one bullet give two marks on one path.
    _, tid = _check_setup(db_path, client)
    path = "experience[0].bullets"
    out = client.post(
        f"/api/tailored/{tid}/field",
        json={"path": path, "value": ["Led the Grafana rollout"]},
        headers=JSON,
    ).json()
    zones = {m["zone"] for m in out["marks"] if m["path"] == path}
    assert zones == {"red", "yellow"}
    soup = BeautifulSoup(
        client.get(f"/cv/tailored/{tid}", headers=ME).text, "html.parser"
    )
    box = soup.select_one(f"[data-edit='{path}']")
    assert box is not None
    field = box.find_parent(class_="tfield")
    assert field is not None
    assert field.select(".tmark--red") and field.select(".tmark--yellow")


def test_undo_leaves_no_copy_of_the_cv(client, db_path):
    # Review I3: undo cascades to the tailored CV; its bytes must not stay in the file.
    _master(db_path)
    decision = _swipe(client, 1)
    _stored(db_path, decision)
    response = client.post(f"/decisions/{decision}/undo", json={}, headers=JSON)
    assert response.status_code == 200
    wal = db_path.with_name(db_path.name + "-wal")
    for file in (db_path, wal):
        if file.exists():
            assert b"%PDF-1.4 tailored" not in file.read_bytes()


def test_stored_pick_problem_does_not_block_approval(client, db_path):
    # Review I5: build_tailored already dropped the bad pick; nothing is left to fix.
    _, tid = _check_setup(db_path, client, pdf=False)
    _fix_reds(client, tid)
    conn = _db(db_path)
    set_status(
        conn,
        tid,
        "draft",
        at=NOW,
        problems=["experience: no item 7", "languages: item 0 twice"],
    )
    conn.commit()
    conn.close()
    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    assert out["problems"] == []
    assert out["can_approve"] is True


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_photo_upload_and_get(client):
    response = client.post(
        "/api/me/photo", json={"data": _b64(sample_png())}, headers=JSON
    )
    assert response.status_code == 200
    assert response.json()["photo_at"]
    got = client.get("/me/photo", headers=ME)
    assert got.status_code == 200
    assert got.headers["content-type"] == "image/png"
    assert got.headers["cache-control"] == "no-store"
    assert got.content == sample_png()


def test_photo_other_account(client):
    client.post("/api/me/photo", json={"data": _b64(sample_png())}, headers=JSON)
    assert client.get("/me/photo", headers=OTHER).status_code == 404


def test_photo_not_base64(client):
    client.post("/api/me/photo", json={"data": _b64(sample_png())}, headers=JSON)
    response = client.post("/api/me/photo", json={"data": "%%%"}, headers=JSON)
    assert response.status_code == 422
    assert client.get("/me/photo", headers=ME).content == sample_png()


def test_photo_wrong_type(client):
    data = _b64(b"GIF89a" + b"x" * 100)
    response = client.post("/api/me/photo", json={"data": data}, headers=JSON)
    assert response.status_code == 422
    assert t("photo.error.type") in response.text
    assert client.get("/me/photo", headers=ME).status_code == 404


def test_photo_too_big(client):
    data = _b64(b"\xff\xd8\xff" + b"x" * MAX_PHOTO_BYTES)
    response = client.post("/api/me/photo", json={"data": data}, headers=JSON)
    assert response.status_code == 413
    assert t("photo.error.too_big") in response.text


def _left_behind(db_path: Path, marker: bytes) -> bool:
    files = [db_path, db_path.with_name(db_path.name + "-wal")]
    return any(marker in f.read_bytes() for f in files if f.exists())


def test_photo_remove_leaves_no_copy(client, db_path):
    first = b"\xff\xd8\xffMARKER-9d-one" + b"x" * 5000
    client.post("/api/me/photo", json={"data": _b64(first)}, headers=JSON)
    second = b"\xff\xd8\xffMARKER-9d-two" + b"x" * 5000
    client.post("/api/me/photo", json={"data": _b64(second)}, headers=JSON)
    assert not _left_behind(db_path, b"MARKER-9d-one")  # a replace

    response = client.post("/api/me/photo/remove", json={}, headers=JSON)
    assert response.json() == {"photo_at": None}
    assert client.get("/me/photo", headers=ME).status_code == 404
    assert not _left_behind(db_path, b"MARKER-9d-two")  # a remove


def test_photo_form_post_refused(client):
    response = client.post(
        "/api/me/photo", content=b"data=x", headers={**ME, "Content-Type": "text/plain"}
    )
    assert response.status_code == 415


def test_me_shows_photo(client):
    page = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    assert page.select_one(".me-photo--empty") is not None
    assert page.select_one("img.me-photo") is None
    assert page.select_one("[data-photo-remove]") is None
    assert page.select_one("[data-photo-edit]") is not None

    client.post("/api/me/photo", json={"data": _b64(sample_png())}, headers=JSON)
    page = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    img = page.select_one("img.me-photo")
    assert img is not None and str(img["src"]).startswith("/me/photo?v=")
    assert page.select_one("[data-photo-remove]") is not None


def _approve_after_photo(client, db_path, change) -> str:
    """Approve a draft whose PDF is fresh, after `change(conn)` touched the photo."""
    _, tid = _check_setup(db_path, client)
    _fix_reds(client, tid)
    conn = _db(db_path)
    conn.execute("UPDATE tailored_cvs SET pdf = x'25504446', pages = 1")
    change(conn)
    conn.commit()
    conn.close()
    response = client.post(f"/api/tailored/{tid}/approve", json={}, headers=JSON)
    assert response.status_code == 200
    return response.json()["status"]


def _draft_time(conn) -> datetime:
    made = conn.execute("SELECT created_at FROM tailored_cvs").fetchone()[0]
    return datetime.fromisoformat(made)


def test_approve_after_new_photo_renders(client, db_path):
    def later(conn):
        set_photo(conn, 1, sample_png(), at=_draft_time(conn) + timedelta(minutes=5))

    assert _approve_after_photo(client, db_path, later) == "rendering"


def test_approve_after_photo_removed_renders(client, db_path):
    def removed(conn):
        made = _draft_time(conn)
        set_photo(conn, 1, sample_png(), at=made - timedelta(days=1))
        set_photo(conn, 1, None, at=made + timedelta(minutes=5))

    assert _approve_after_photo(client, db_path, removed) == "rendering"


def test_approve_photo_older_than_draft_is_immediate(client, db_path):
    def earlier(conn):
        set_photo(conn, 1, sample_png(), at=_draft_time(conn) - timedelta(days=1))

    assert _approve_after_photo(client, db_path, earlier) == "approved"


def test_me_empty_after_remove(client):
    client.post("/api/me/photo", json={"data": _b64(sample_png())}, headers=JSON)
    client.post("/api/me/photo/remove", json={}, headers=JSON)
    page = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    assert page.select_one(".me-photo--empty") is not None
    assert page.select_one("img.me-photo") is None


def _all_marks(view: dict) -> list[dict]:
    marks = list(view["other"])
    for section in view["sections"]:
        for item in section["items"]:
            marks += item["marks"]
            for field in item["fields"]:
                marks += field["marks"]
    return marks


def test_api_tailored_view_has_marks(client, db_path):
    _, tid = _check_setup(db_path, client)

    view = client.get(f"/api/tailored/{tid}/view", headers=ME).json()

    out = client.get(f"/api/tailored/{tid}", headers=ME).json()
    assert view["out"] == out
    assert view["sections"] and view["sections"][0]["title"]
    zones = sorted(m["zone"] for m in _all_marks(view))
    assert zones == sorted(m["zone"] for m in out["marks"]) and zones
    yellow = next(m for m in _all_marks(view) if m["zone"] == "yellow")
    assert set(yellow) == {
        "path",
        "zone",
        "text",
        "detail",
        "kind",
        "notes",
        "confirmed",
    }


def test_api_tailored_view_404(client, db_path):
    _, tid = _check_setup(db_path, client)
    assert client.get(f"/api/tailored/{tid}/view", headers=OTHER).status_code == 404


def _requests_done(db_path: Path, decision: int) -> None:
    """The like's tailor request finished (the worker wrote the stored CV)."""
    conn = _db(db_path)
    conn.execute(
        "UPDATE ai_requests SET status = 'done' WHERE decision_id = ?", (decision,)
    )
    conn.commit()
    conn.close()


def test_saved_row_carries_cv(client, db_path):
    _master(db_path)
    first = _swipe(client, 1)
    _swipe(client, 2)
    _stored(db_path, first, "approved")
    _requests_done(db_path, first)

    rows = client.get("/api/saved", headers=ME).json()["jobs"]

    by_decision = {r["decision_id"]: r["cv"] for r in rows}
    approved = by_decision[first]
    assert approved["stage"] == "approved"
    # The test jobs have no company.
    assert approved["pdf_name"] == "Rendszergazda 1.pdf"
    assert approved["pdf_size"] == len(b"%PDF-1.4 tailored")
    assert approved["approved_at"] == NOW.isoformat()
    other = next(cv for d, cv in by_decision.items() if d != first)
    assert other["stage"] in ("queued", "none") and other["pdf_name"] is None
    assert (other["pdf_size"], other["approved_at"]) == (None, None)


def test_saved_row_draft_has_no_pdf_name(client, db_path):
    decision, tid = _check_setup(db_path, client)
    _requests_done(db_path, decision)
    [row] = client.get("/api/saved", headers=ME).json()["jobs"]
    assert (row["cv"]["stage"], row["cv"]["tailored_id"]) == ("draft", tid)
    cv = row["cv"]
    assert (cv["pdf_name"], cv["pdf_size"], cv["approved_at"]) == (None, None, None)


@pytest.mark.parametrize(
    ("title", "company", "expected"),
    [
        ("IT Support Engineer", "Veeva", "IT Support Engineer - Veeva.pdf"),
        ("Rendszergazda", "Árvíztűrő Kft.", "Rendszergazda - Arvizturo Kft.pdf"),
        ("IT Support Engineer", None, "IT Support Engineer.pdf"),
        (None, "Veeva", "Veeva.pdf"),
        ("  ", "  ", "CV.pdf"),
        ("Helpdesk", 'A/B "C"', "Helpdesk - AB C.pdf"),
        (
            "Senior IT Support Engineer, Service Desk and Field Services (L2)",
            "Veeva",
            "Senior IT Support Engineer, Service Desk - Veeva.pdf",
        ),
    ],
)
def test_pdf_filename(title, company, expected):
    assert pdf_filename(title, company) == expected


@pytest.mark.parametrize(
    ("text", "limit", "expected"),
    [
        ("Veeva", 40, "Veeva"),  # short enough: as it is
        ("abc def", 7, "abc def"),  # exactly the limit
        ("abc def ghi", 7, "abc def"),  # the cut falls on a space
        ("Senior IT Support Engineer", 15, "Senior IT"),  # no half words
        ("IT Support, Helpdesk (L1)", 13, "IT Support"),  # no "," left at the end
        ("Rendszer - uzemelteto", 12, "Rendszer"),  # no " -" left at the end
        ("Supercalifragilistic", 10, "Supercalif"),  # one long word: a hard cut
    ],
)
def test_shorten(text, limit, expected):
    assert shorten(text, limit) == expected


def test_check_screen_lists_picked_portfolio(client, db_path):
    # 2026-11-11: a picked portfolio item shows on the check screen, name and link.
    _, tid = _check_setup(db_path, client)
    conn = _db(db_path)
    cv = sample_tailored()
    cv.portfolio = [sample_cv().portfolio[0]]
    conn.execute(
        "UPDATE tailored_cvs SET cv = ? WHERE id = ?", (cv.model_dump_json(), tid)
    )
    conn.commit()
    conn.close()
    view = client.get(f"/api/tailored/{tid}/view", headers=ME).json()
    portfolio = next(s for s in view["sections"] if s["name"] == "portfolio")
    [item] = portfolio["items"]
    assert (item["head"], item["sub"]) == ("Saját weboldal", "example.hu/minta")


# ---- Folded like the master CV (iPhone design, Part 3 step 4) ----------------------


def _soup(client: TestClient, url: str) -> BeautifulSoup:
    response = client.get(url, headers=ME)
    assert response.status_code == 200
    return BeautifulSoup(response.text, "html.parser")


def test_tailored_sections_fold_with_marks(client, db_path):
    _, tid = _check_setup(db_path, client)
    soup = _soup(client, f"/cv/tailored/{tid}")
    sections = {d["data-section"]: d for d in soup.select("details.cv-section")}
    assert sections and not any(d.has_attr("open") for d in sections.values())
    skills = sections["skills"]
    assert skills.select_one(".cv-section__flag--blocked") is not None
    line = skills.select_one(".cv-section__line")
    assert line is not None and line.text.strip().endswith("skills")
    summary = sections["summary"].select_one(".cv-section__line")
    assert summary is not None and summary.text.strip()


def test_tailored_draft_fields_open_an_editor(client, db_path):
    _, tid = _check_setup(db_path, client)
    soup = _soup(client, f"/cv/tailored/{tid}")
    button = soup.select_one("button[data-edit='summary']")
    assert button is not None and button["data-kind"] == "area"
    assert len(soup.select("dialog.tedit")) == 1


def test_tailored_approved_is_plain_text(client, db_path):
    _, tid = _check_setup(db_path, client, "approved")
    soup = _soup(client, f"/cv/tailored/{tid}")
    assert soup.select_one("[data-edit]") is None
    assert soup.select_one("dialog") is None
    assert soup.select_one(".tfield__text")


def test_tailored_opens_the_asked_section(client, db_path):
    _, tid = _check_setup(db_path, client)
    soup = _soup(client, f"/cv/tailored/{tid}?open=skills")
    opened = [d["data-section"] for d in soup.select("details.cv-section[open]")]
    assert opened == ["skills"]


def test_tailored_speaks_hungarian(client, db_path):
    _, tid = _check_setup(db_path, client)
    conn = _db(db_path)
    set_language(conn, 1, "hu")
    conn.commit()
    conn.close()
    soup = _soup(client, f"/cv/tailored/{tid}")
    line = soup.select_one("details[data-section=skills] .cv-section__line")
    assert line is not None and line.text.strip().endswith("készség")


def test_auto_approve_setting_round_trips(client):
    # 2026-12-14: "Approve CVs automatically", off by default.
    assert client.get("/api/settings", headers=ME).json()["auto_approve_cv"] is False
    on = client.post("/api/settings", json={"auto_approve_cv": True}, headers=JSON)
    assert on.status_code == 200 and on.json()["auto_approve_cv"] is True
    page = client.get("/settings", headers=ME).text
    assert 'data-auto-approve="true" aria-pressed="true"' in page


def test_saved_while_the_pdf_is_drawn_asks_for_nothing(client, db_path):
    decision, tid = _check_setup(db_path, client, "rendering")
    conn = _db(db_path)
    request = open_request_for(conn, 1, decision)
    assert request is not None
    finish_request(conn, request.id, "done", at=NOW)
    conn.commit()
    conn.close()
    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")
    row = soup.select_one(".saved-row")
    assert row is not None
    assert t("cv.tailored.rendering") in row.text
    assert t("saved.cv_check") not in row.text
    assert t("saved.check_cv") not in row.text
    assert soup.select_one("[data-cv-poll]") is not None  # reloads when it is ready
    page = BeautifulSoup(
        client.get(f"/cv/tailored/{tid}", headers=ME).text, "html.parser"
    )
    back = page.select_one(".jf-btn--icon[href^='/saved']")
    assert back is not None and back["aria-label"] == "Back"
