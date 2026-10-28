"""The web side of the tailored CV: the trigger on a like, Make CV, Saved, the setting."""

from datetime import datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from factories import sample_contact, sample_cv, sample_tailored
from fastapi.testclient import TestClient
from test_web import JSON, ME, make_db, web_settings

from job_finder.db import open_db
from job_finder.db.accounts import add_account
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
from job_finder.web.tailored import ERROR_KEYS, error_text, tailored_stage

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
    assert response.json() == {"cv_after_like": False}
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
    me = client.get("/me", headers=ME)
    pressed = BeautifulSoup(me.text, "html.parser").select_one("[data-cv-after-like]")
    assert pressed is not None and pressed["aria-pressed"] == "false"
    on = client.post("/api/settings", json={"cv_after_like": True}, headers=JSON)
    assert on.json() == {"cv_after_like": True}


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
    assert "CV to check" in text
    assert "CV ready" in text
    assert soup.select_one(f'a[href="/cv/tailored/{_tid(db_path, draft)}"]')
    assert soup.select_one(f'a[href="/cv/tailored/{_tid(db_path, approved)}/pdf"]')
    # only a CV that is being written makes the page poll
    assert soup.select_one("[data-cv-poll]") is not None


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
