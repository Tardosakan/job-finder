import json
from datetime import datetime, timedelta, timezone

import pytest
from factories import card

from job_finder.db.decisions import (
    AlreadyDecided,
    NotALike,
    Swipe,
    add_decision,
    all_decisions,
    clear_decisions,
    decided_posting_ids,
    latest_decision,
    mark_applied,
    saved_jobs,
    swipe_counts,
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


def test_mark_applied_sets_date_once(db, profile):
    decision_id = like(db, profile, 1)
    assert (
        mark_applied(db, profile, decision_id, at=AT, by="hand")
        == "2026-10-19T09:00:00+02:00"
    )
    later = AT + timedelta(days=2)
    assert mark_applied(db, profile, decision_id, at=later, by="hand") == AT.isoformat()


def test_mark_applied_refuses_a_pass(db, profile):
    decision_id = like(db, profile, 1, "pass")
    with pytest.raises(NotALike):
        mark_applied(db, profile, decision_id, at=AT, by="hand")


def test_mark_applied_unknown_or_other_profile(db, profile):
    other = db.execute(
        "INSERT INTO profiles (name, created_at) VALUES ('friend', ?)",
        (AT.isoformat(),),
    ).lastrowid
    assert other is not None
    theirs = like(db, other, 1)
    assert mark_applied(db, profile, theirs, at=AT, by="hand") is None
    assert mark_applied(db, profile, 999, at=AT, by="hand") is None
    row = db.execute("SELECT applied_at FROM decisions WHERE id = ?", (theirs,))
    assert row.fetchone()[0] is None


def test_saved_jobs_likes_newest_first_with_closed(db, profile):
    first = like(db, profile, 1)
    like(db, profile, 2, "pass")
    third = like(db, profile, 3)
    db.execute("UPDATE postings SET closed_at = '2026-10-18' WHERE id = 1")
    rows = saved_jobs(db, profile)
    assert [r["decision_id"] for r in rows] == [third, first]
    assert rows[1]["closed_at"] == "2026-10-18"
    assert {"title", "company", "url", "decided_at", "applied_at", "score"} <= set(
        rows[0].keys()
    )
    assert rows[0]["score"] == 1  # the snapshot from the swipe


def test_all_decisions_newest_first_with_title(db, profile):
    first = like(db, profile, 1)
    second = like(db, profile, 2, "pass")
    rows = all_decisions(db, profile)
    assert [r["id"] for r in rows] == [second, first]
    assert rows[0]["title"] == "Job 2"
    assert rows[0]["score"] == 1 and rows[0]["prefs_fingerprint"] == "abc123def456"


def test_swipe_counts(db, profile):
    like(db, profile, 1)
    applied = like(db, profile, 2)
    mark_applied(db, profile, applied, at=AT, by="hand")
    add_decision(
        db, profile, 3, "like", Ranking(0, True, ()), "card", "abc123def456", at=AT
    )
    assert swipe_counts(db, profile) == (3, 0, 1, 1)  # liked, passed, rescued, applied
    assert swipe_counts(db, profile).rescued == 1


def test_clear_decisions_keeps_applied_unless_asked(db, profile):
    like(db, profile, 1, "pass")
    applied = like(db, profile, 2)
    mark_applied(db, profile, applied, at=AT, by="hand")
    assert clear_decisions(db, profile, include_applied=False) == 1
    assert [r["id"] for r in all_decisions(db, profile)] == [applied]
    assert clear_decisions(db, profile, include_applied=True) == 1
    assert all_decisions(db, profile) == []
    assert decided_posting_ids(db, profile) == set()


def test_clear_decisions_leaves_other_profiles(db, profile):
    db.execute(
        "INSERT INTO profiles (id, name, created_at) VALUES (2, 'grc', '2026-10-22')"
    )
    like(db, profile, 1)
    other = like(db, 2, 1)
    assert clear_decisions(db, profile, include_applied=True) == 1
    assert [r["id"] for r in all_decisions(db, 2)] == [other]


def test_undo_last_skips_jobs_added_by_hand(db, profile):
    from job_finder.db.added import add_job

    swiped = like(db, profile, 1)
    added = add_job(db, profile, text="Rendszergazda\n\nA pasted ad.", link=None, at=AT)

    # Adding a job is not a swipe: the last swipe can still be undone.
    assert undo_last(db, profile, swiped) is True
    # The added job's own like is the newest of its kind, so it can go too.
    assert undo_last(db, profile, added.decision_id) is True


def test_undo_last_added_job_refused_behind_a_newer_one(db, profile):
    from job_finder.db.added import add_job

    first = add_job(db, profile, text="Egy\n\nA pasted ad.", link=None, at=AT)
    add_job(db, profile, text="Kettő\n\nAnother pasted ad.", link=None, at=AT)

    assert undo_last(db, profile, first.decision_id) is False
