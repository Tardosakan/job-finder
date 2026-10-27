from datetime import datetime, timedelta

import pytest

from job_finder.config import price_of
from job_finder.db.accounts import add_account
from job_finder.db.extractions import log_ai_call
from job_finder.db.requests import (
    claim_next,
    drop_pdfs,
    fail_stale,
    finish_request,
    latest_request,
    open_request,
    queue_request,
    request_input,
    worker_spend_usd,
)
from job_finder.extract.ai import Usage

NOW = datetime(2026, 10, 27, 9, 0).astimezone()


def _account(db, name: str) -> int:
    return add_account(db, name).id


def test_queue_claim_finish(db):
    a = _account(db, "a")
    first = queue_request(
        db, a, "cv_import", at=NOW, input=b"%PDF-1", input_name="cv.pdf"
    )
    second = queue_request(db, a, "cv_translate", at=NOW)

    claimed = claim_next(db, at=NOW)
    assert claimed is not None
    assert claimed.id == first
    assert claimed.status == "running"
    assert claimed.input_name == "cv.pdf"
    started = db.execute("SELECT started_at FROM ai_requests WHERE id = ?", (first,))
    assert started.fetchone()[0] is not None

    again = claim_next(db, at=NOW)
    assert again is not None and again.id == second
    assert claim_next(db, at=NOW) is None

    finish_request(db, first, "failed", at=NOW, error="cv.error.scanned")
    done = latest_request(db, a, "cv_import")
    assert done is not None
    assert (done.status, done.error) == ("failed", "cv.error.scanned")


def test_open_request_ignores_finished(db):
    a = _account(db, "a")
    request_id = queue_request(db, a, "cv_import", at=NOW, input=b"x")
    assert open_request(db, a, "cv_import") is not None
    finish_request(db, request_id, "done", at=NOW)
    assert open_request(db, a, "cv_import") is None
    assert open_request(db, a, "cv_translate") is None


def test_fail_stale_marks_running_failed(db):
    a = _account(db, "a")
    running = queue_request(db, a, "cv_import", at=NOW)
    queued = queue_request(db, a, "cv_translate", at=NOW)
    claim_next(db, at=NOW)

    assert fail_stale(db, at=NOW) == 1
    rows = dict(db.execute("SELECT id, status FROM ai_requests").fetchall())
    assert rows == {running: "failed", queued: "queued"}
    error = db.execute("SELECT error FROM ai_requests WHERE id = ?", (running,))
    assert error.fetchone()[0] == "cv.error.restarted"


def test_drop_pdfs_only_that_account(db):
    a, b = _account(db, "a"), _account(db, "b")
    of_a = queue_request(db, a, "cv_import", at=NOW, input=b"%PDF-a")
    of_b = queue_request(db, b, "cv_import", at=NOW, input=b"%PDF-b")
    for request_id in (of_a, of_b):
        finish_request(db, request_id, "failed", at=NOW, error="cv.error.ai_down")
    waiting = queue_request(db, a, "cv_import", at=NOW, input=b"%PDF-new")

    drop_pdfs(db, a)

    assert request_input(db, waiting) == b"%PDF-new"  # still to be read

    assert request_input(db, of_a) is None
    assert request_input(db, of_b) == b"%PDF-b"


def _call(db, purpose: str, model: str, at: datetime, tokens: tuple[int, int]) -> None:
    log_ai_call(
        db,
        run_id=None,
        posting_id=None,
        purpose=purpose,
        model=model,
        prompt_version="v",
        outcome="ok",
        usage=Usage(*tokens),
        at=at,
    )


def test_worker_spend_counts_cv_calls_this_month(db):
    _call(db, "cv_import", "claude-opus-5-5", NOW, (1_000_000, 100_000))
    _call(db, "extract", "claude-opus-5-5", NOW, (1_000_000, 100_000))
    _call(db, "cv_import", "claude-opus-5-5", NOW - timedelta(days=30), (1_000_000, 0))

    assert worker_spend_usd(db, now=NOW) == pytest.approx(6.00)


def test_unknown_model_priced_at_highest():
    assert price_of("claude-new") == (4.00, 20.00)
    assert price_of("claude-haiku-5-5") == (0.10, 0.50)
