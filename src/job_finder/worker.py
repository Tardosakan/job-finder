"""The worker: picks up AI request rows, calls Claude, stores the result.

The web app only writes request rows and stays offline; this is the one long-running
process that talks to the AI for CVs. Each step commits, so a crash leaves at most one
request `running`, and the next start marks it failed.
"""

import logging
import signal
import sqlite3
import time
from collections.abc import Callable
from datetime import datetime
from typing import Literal, Protocol

from job_finder.config import Settings
from job_finder.cv.ai import CV_IMPORT_VERSION, CV_TRANSLATE_VERSION, CvInvalid
from job_finder.cv.checks import changed_words, contact_in_body
from job_finder.cv.model import ImportAnswer, MasterCV
from job_finder.cv.pdf import PdfRefused, pdf_text
from job_finder.db.cv import get_cv, save_draft
from job_finder.db.extractions import log_ai_call
from job_finder.db.requests import (
    AiRequest,
    Status,
    checkpoint_wal,
    claim_next,
    drop_pdfs,
    fail_stale,
    finish_request,
    request_input,
    worker_spend_usd,
)
from job_finder.extract.ai import ExtractorUnavailable, Usage

log = logging.getLogger(__name__)


class Reader(Protocol):
    model: str

    def read_cv(self, text: str) -> tuple[ImportAnswer, Usage]: ...

    def translate_cv(
        self, cv: MasterCV, *, to: Literal["hu", "en"]
    ) -> tuple[MasterCV, Usage]: ...


class _Failed(Exception):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


def process_next(
    conn: sqlite3.Connection, reader: Reader, settings: Settings, *, now: datetime
) -> bool:
    """Handle the oldest queued request; False when there is none."""
    with conn:
        request = claim_next(conn, at=now)
    if request is None:
        return False
    log.info(
        "request #%d (%s) for account #%d", request.id, request.kind, request.profile_id
    )
    if worker_spend_usd(conn, now=now) >= settings.ai_monthly_cap_usd:
        _end(conn, request, "refused", "cv.error.cap", now=now)
        return True
    try:
        if request.kind == "cv_import":
            result = _import(conn, reader, request, now=now)
        else:
            result = _translate(conn, reader, request, now=now)
    except _Failed as failed:
        log.warning("request #%d failed: %s", request.id, failed.key)
        _end(conn, request, "failed", failed.key, now=now)
        return True
    except Exception:
        # Whatever else goes wrong fails this request, not the worker and the queue.
        log.exception("request #%d failed unexpectedly", request.id)
        if conn.in_transaction:
            conn.rollback()
        _end(conn, request, "failed", "cv.error.unexpected", now=now)
        return True
    with conn:
        finish_request(conn, request.id, "done", at=now, result_cv_id=result)
    return True


def _end(
    conn: sqlite3.Connection,
    request: AiRequest,
    status: Status,
    key: str,
    *,
    now: datetime,
) -> None:
    """Finish a request that made nothing; a failed import's PDF goes with it."""
    with conn:
        finish_request(conn, request.id, status, at=now, error=key)
        if request.kind == "cv_import":
            drop_pdfs(conn, request.profile_id)  # an upload starts again from scratch
    if request.kind == "cv_import":
        checkpoint_wal(conn)


def _import(
    conn: sqlite3.Connection, reader: Reader, request: AiRequest, *, now: datetime
) -> int:
    data = request_input(conn, request.id)
    if data is None:
        raise _Failed("cv.error.unreadable")
    try:
        text = pdf_text(data)
    except PdfRefused as refused:
        raise _Failed(refused.key) from refused
    answer = _called(conn, reader, request, now=now, call=lambda: reader.read_cv(text))
    with conn:
        return save_draft(
            conn,
            request.profile_id,
            language=answer.language,
            origin="import",
            cv=answer.cv,
            contact=answer.contact,
            unsure=answer.unsure,
            at=now,
        )


def _translate(
    conn: sqlite3.Connection, reader: Reader, request: AiRequest, *, now: datetime
) -> int:
    source = (
        get_cv(conn, request.profile_id, request.source_cv_id)
        if request.source_cv_id is not None
        else None
    )
    if source is None or source.status != "approved":
        raise _Failed("cv.error.source_gone")
    to: Literal["hu", "en"] = "en" if source.language == "hu" else "hu"
    # Only the CV body goes to the AI, so the contact details must not be in it.
    if contact_in_body(source.cv, source.contact):
        raise _Failed("cv.error.contact_in_body")
    cv = _called(
        conn,
        reader,
        request,
        now=now,
        call=lambda: reader.translate_cv(source.cv, to=to),
    )
    with conn:
        return save_draft(
            conn,
            request.profile_id,
            language=to,
            origin="translation",
            cv=cv,
            contact=source.contact,
            unsure=changed_words(source.cv, cv),
            at=now,
        )


def _called[T](
    conn: sqlite3.Connection,
    reader: Reader,
    request: AiRequest,
    *,
    now: datetime,
    call: Callable[[], tuple[T, Usage]],
) -> T:
    """Run one AI call and log it in ai_calls, whatever it answered."""
    version = CV_IMPORT_VERSION if request.kind == "cv_import" else CV_TRANSLATE_VERSION
    try:
        result, usage = call()
    except CvInvalid as invalid:
        _log_call(conn, reader, request, version, "invalid", invalid.usage, now)
        log.warning("request #%d: %s", request.id, invalid.reason)
        raise _Failed("cv.error.ai_invalid") from invalid
    except ExtractorUnavailable as down:
        log.warning("request #%d: AI unavailable: %s", request.id, down.reason)
        raise _Failed("cv.error.ai_down") from down
    _log_call(conn, reader, request, version, "ok", usage, now)
    return result


def _log_call(
    conn: sqlite3.Connection,
    reader: Reader,
    request: AiRequest,
    version: str,
    outcome: str,
    usage: Usage,
    now: datetime,
) -> None:
    with conn:
        log_ai_call(
            conn,
            run_id=None,
            posting_id=None,
            purpose=request.kind,
            model=reader.model,
            prompt_version=version,
            outcome=outcome,
            usage=usage,
            at=now,
        )


def run_worker(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    once: bool,
    reader: Reader,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Work the queue; `once` stops when it is empty. SIGTERM stops between requests."""
    stopping = False

    def stop(signum: int, frame: object) -> None:
        nonlocal stopping
        stopping = True

    if not once:
        signal.signal(signal.SIGTERM, stop)
    with conn:
        stale = fail_stale(conn, at=_now())
    if stale:
        log.warning("marked %d request(s) left running as failed", stale)
    while not stopping:
        if process_next(conn, reader, settings, now=_now()):
            continue
        if once:
            break
        sleep(settings.worker_poll_seconds)
    return 0


def _now() -> datetime:
    return datetime.now().astimezone()
