"""Application confirmations -> the liked job marked applied, with the CV clean-up."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from factories import card, sample_tailored

from job_finder.applied import record_applications, same_name
from job_finder.db.decisions import Swipe, add_decision, mark_applied
from job_finder.db.postings import upsert_cards
from job_finder.db.searches import ensure_default_profile
from job_finder.db.tailored import save_tailored, set_status
from job_finder.rank.ranker import Ranking
from job_finder.sources.base import Application

AT = datetime(2026, 10, 15, 9, 0, tzinfo=timezone(timedelta(hours=2)))
SENT = datetime(2026, 10, 16, 18, 4, 30, tzinfo=timezone(timedelta(hours=2)))
TITLE, COMPANY = "IT Ügyfélszolgálati munkatárs", "Példa Informatika Zrt."
MINE, FRIENDS = "me@example.com", "friend@example.com"
OWNERS = {MINE: "default", FRIENDS: "friend"}


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (TITLE, TITLE, True),
        ("it ügyfélszolgálati MUNKATÁRS", TITLE, True),
        ("IT  Ügyfélszolgálati munkatárs ", TITLE, True),
        ("IT munkatárs", TITLE, False),
        (TITLE, None, False),
        ("IT Ugyfelszolgalati munkatars", TITLE, False),
    ],
    ids=["equal", "case", "spaces", "different", "none", "accents"],
)
def test_same_name(a: str, b: str | None, same: bool) -> None:
    assert same_name(a, b) is same


@pytest.fixture
def world(db) -> dict[str, int]:
    """Two profiles; posting 1 is the job in the email, posting 2 another job."""
    me = ensure_default_profile(db)
    friend = db.execute(
        "INSERT INTO profiles (name, created_at) VALUES ('friend', ?)",
        (AT.isoformat(),),
    ).lastrowid
    assert friend is not None
    jobs = [
        replace(card(1), title=TITLE, company=COMPANY),
        replace(card(2), company=COMPANY),
    ]
    upsert_cards(db, jobs, seen_on=AT.date(), run_id=None)
    db.commit()
    return {"me": me, "friend": friend}


def _decide(db, profile: int, posting: int, swipe: Swipe = "like") -> int:
    return add_decision(
        db,
        profile,
        posting,
        swipe,
        Ranking(0, False, ()),
        "ai",
        "fp",
        at=AT,
    )


def _application(to: str = MINE, sent: datetime = SENT) -> Application:
    return Application(to, TITLE, COMPANY, sent)


def _applied_at(db, decision_id: int) -> str | None:
    row = db.execute("SELECT applied_at FROM decisions WHERE id = ?", (decision_id,))
    return row.fetchone()[0]


def _applied_by(db, decision_id: int) -> str | None:
    row = db.execute("SELECT applied_by FROM decisions WHERE id = ?", (decision_id,))
    return row.fetchone()[0]


def test_marks_the_one_liked_match(db, world) -> None:
    decision = _decide(db, world["me"], 1)
    _decide(db, world["me"], 2)
    tailored = save_tailored(
        db,
        world["me"],
        decision,
        master_cv_id=None,
        language="hu",
        section_set="it",
        cv=sample_tailored(),
        problems=[],
        pdf=b"%PDF-1.7 x",
        pages=1,
        at=AT,
    )
    set_status(db, tailored, "approved", at=AT)
    assert record_applications(db, [_application()], OWNERS) == 1
    assert _applied_at(db, decision) == SENT.isoformat(timespec="seconds")
    assert _applied_by(db, decision) == "email"
    row = db.execute("SELECT status, pdf, cv, sent_at FROM tailored_cvs").fetchone()
    assert (row["status"], row["pdf"]) == ("sent", None)
    assert row["cv"] and row["sent_at"]


def test_read_twice_keeps_the_first_date(db, world) -> None:
    decision = _decide(db, world["me"], 1)
    record_applications(db, [_application()], OWNERS)
    later = _application(sent=SENT + timedelta(days=1))
    assert record_applications(db, [later], OWNERS) == 0
    assert _applied_at(db, decision) == SENT.isoformat(timespec="seconds")


def test_second_mark_keeps_who_and_when(db, world) -> None:
    decision = _decide(db, world["me"], 1)
    record_applications(db, [_application()], OWNERS)
    mark_applied(db, world["me"], decision, at=SENT + timedelta(days=1), by="hand")
    assert _applied_by(db, decision) == "email"
    assert _applied_at(db, decision) == SENT.isoformat(timespec="seconds")


def test_two_matches_mark_nothing(db, world) -> None:
    db.execute("UPDATE postings SET title = ? WHERE id = 2", (TITLE,))  # a repost
    first, second = _decide(db, world["me"], 1), _decide(db, world["me"], 2)
    assert record_applications(db, [_application()], OWNERS) == 0
    assert _applied_at(db, first) is None and _applied_at(db, second) is None


def test_repost_marked_by_hand_keeps_the_other_open(db, world) -> None:
    db.execute("UPDATE postings SET title = ? WHERE id = 2", (TITLE,))  # a repost
    first, second = _decide(db, world["me"], 1), _decide(db, world["me"], 2)
    mark_applied(
        db, world["me"], first, at=AT, by="hand"
    )  # tapped "Mark applied" on one
    assert record_applications(db, [_application()], OWNERS) == 0
    assert _applied_at(db, second) is None


def test_not_liked_marks_nothing(db, world) -> None:
    passed = _decide(db, world["me"], 1, "pass")
    assert record_applications(db, [_application()], OWNERS) == 0
    assert _applied_at(db, passed) is None


def test_unknown_address_marks_nothing(db, world) -> None:
    decision = _decide(db, world["me"], 1)
    stranger = _application(to="stranger@example.com")
    assert record_applications(db, [stranger], OWNERS) == 0
    assert record_applications(db, [_application()], {}) == 0
    assert _applied_at(db, decision) is None


def test_other_profiles_like_is_not_touched(db, world) -> None:
    theirs = _decide(db, world["friend"], 1)
    assert record_applications(db, [_application()], OWNERS) == 0
    assert _applied_at(db, theirs) is None
