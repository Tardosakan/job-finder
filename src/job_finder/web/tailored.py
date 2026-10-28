"""A tailored CV on the phone: the stage of each liked job, for Saved and the API.

The web app only queues requests and reads stored CVs; the worker writes and renders them.
"""

import sqlite3
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from job_finder.db.requests import AiRequest, worker_spend_usd
from job_finder.db.tailored import StoredTailored
from job_finder.web.strings import t

Stage = Literal[
    "none",
    "queued",
    "working",
    "failed",
    "refused",
    "draft",
    "rendering",
    "approved",
    "sent",
]

# Every error key the worker can write (ai_requests.error), spelled out so the strings
# tests see each one in use.
ERROR_KEYS = (
    "cv.error.ad_short",
    "cv.error.ad_unread",
    "cv.error.ad_vague",
    "cv.error.no_master_hu",
    "cv.error.no_master_en",
    "cv.error.contact_in_body",
    "cv.error.not_liked",
    "cv.error.source_gone",
    "cv.error.cap",
    "cv.error.ai_down",
    "cv.error.ai_invalid",
    "cv.error.unexpected",
    "cv.error.restarted",
    "cv.error.busy",
    "cv.error.already_sent",
    "cv.error.not_ready",
)


class TailoredStateOut(BaseModel):
    decision_id: int
    stage: Stage
    error: str | None  # a strings key: cv.error.*
    tailored_id: int | None


def tailored_stage(
    request: AiRequest | None, stored: StoredTailored | None, *, decision_id: int = 0
) -> TailoredStateOut:
    """Where a liked job's CV is. An open request wins, then the stored CV, then how
    the last request ended (an older finished request never hides a stored CV)."""
    if request is not None and request.status in ("queued", "running"):
        stage: Stage = "queued" if request.status == "queued" else "working"
        return _out(request, stored, stage, None, decision_id)
    if stored is not None:
        return _out(request, stored, stored.status, None, decision_id)
    if request is not None and request.status in ("failed", "refused"):
        return _out(request, stored, request.status, request.error, decision_id)
    return _out(request, stored, "none", None, decision_id)


def _out(
    request: AiRequest | None,
    stored: StoredTailored | None,
    stage: Stage,
    error: str | None,
    decision_id: int,
) -> TailoredStateOut:
    found = request.decision_id if request else stored.decision_id if stored else None
    return TailoredStateOut(
        decision_id=found if found is not None else decision_id,
        stage=stage,
        error=error,
        tailored_id=stored.id if stored else None,
    )


def error_text(
    conn: sqlite3.Connection, error: str | None, *, cap: float, now: datetime
) -> str:
    """Why a CV failed, in plain words; the cap's text names the month's spend."""
    if error == "cv.error.cap":
        spent = worker_spend_usd(conn, now=now)
        return t(error, cap=f"${cap:.2f}", spent=f"${spent:.2f}")
    if error not in ERROR_KEYS:  # a value this version does not know: never a 500
        error = "cv.error.unexpected"
    return t(error)


class SavedCv(BaseModel):
    """What the Saved row says about its CV."""

    stage: Stage
    text: str | None  # why it failed, for failed and refused
    tailored_id: int | None


def saved_cv(
    state: TailoredStateOut, conn: sqlite3.Connection, *, cap: float, now: datetime
) -> SavedCv:
    text = None
    if state.stage in ("failed", "refused"):
        text = error_text(conn, state.error, cap=cap, now=now)
    return SavedCv(stage=state.stage, text=text, tailored_id=state.tailored_id)
