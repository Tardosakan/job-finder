import json
from datetime import datetime, timedelta, timezone

import pytest
from factories import card

from job_finder.db.decisions import (
    AlreadyDecided,
    Swipe,
    add_decision,
    latest_decision,
    undo_last,
)
from job_finder.db.postings import upsert_cards
from job_finder.db.searches import ensure_default_profile
from job_finder.rank.ranker import Ranking, Reason

AT = datetime(2026, 10, 19, 9, 0, tzinfo=timezone(timedelta(hours=2)))
RANKING = Ranking(
    score=1,
    hidden=False,
    reasons=(
        Reason("boost", 3, "linux: linux, bash"),
        Reason("push_down", -2, "shifts"),
    ),
)


@pytest.fixture
def profile(db) -> int:
    profile_id = ensure_default_profile(db)
    upsert_cards(db, [card(1), card(2), card(3)], seen_on=AT.date(), run_id=None)
    db.commit()
    return profile_id


def like(db, profile: int, posting_id: int, swipe: Swipe = "like") -> int:
    return add_decision(
        db, profile, posting_id, swipe, RANKING, "ai", "abc123def456", at=AT
    )


def test_add_decision_stores_snapshot(db, profile):
    decision_id = like(db, profile, 2)
    row = db.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
    assert (row["profile_id"], row["posting_id"], row["swipe"]) == (profile, 2, "like")
    assert row["decided_at"] == "2026-10-19T09:00:00+02:00"
    assert (row["score"], row["hidden"], row["facts_source"]) == (1, 0, "ai")
    assert row["prefs_fingerprint"] == "abc123def456"
    assert json.loads(row["reasons"]) == [
        {"action": "boost", "points": 3, "text": "linux: linux, bash"},
        {"action": "push_down", "points": -2, "text": "shifts"},
    ]
    assert row["applied_at"] is None


def test_add_decision_twice_raises(db, profile):
    like(db, profile, 2)
    with pytest.raises(AlreadyDecided):
        like(db, profile, 2, "pass")
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 1


def test_latest_decision(db, profile):
    assert latest_decision(db, profile) is None
    like(db, profile, 3)
    second = like(db, profile, 1)
    latest = latest_decision(db, profile)
    assert latest is not None
    assert latest["id"] == second


def test_undo_last_deletes_only_the_latest(db, profile):
    first = like(db, profile, 1)
    second = like(db, profile, 2)
    assert undo_last(db, profile, first) is False
    assert undo_last(db, profile, second) is True
    # Now the first one is the latest, so it can go too.
    assert undo_last(db, profile, first) is True
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0


def test_undo_last_refuses_once_applied(db, profile):
    decision_id = like(db, profile, 1)
    db.execute(
        "UPDATE decisions SET applied_at = ? WHERE id = ?",
        (AT.isoformat(), decision_id),
    )
    assert undo_last(db, profile, decision_id) is False
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 1


def test_undo_last_refuses_another_profiles_decision(db, profile):
    other = db.execute(
        "INSERT INTO profiles (name, created_at) VALUES ('friend', ?)",
        (AT.isoformat(),),
    ).lastrowid
    assert other is not None
    theirs = like(db, other, 1)
    assert undo_last(db, profile, theirs) is False
    assert undo_last(db, profile, 999) is False
