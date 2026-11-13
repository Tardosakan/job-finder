"""Hand-added jobs: the store (docs/plan-add-job.md, Task 1 and 2)."""

from datetime import datetime, timedelta, timezone

import pytest
from factories import ai_facts, card, sample_ad

from job_finder.db.accounts import add_account
from job_finder.db.added import (
    add_job,
    added_text,
    drop_orphans,
    remove_added,
    set_heading,
)
from job_finder.db.decisions import mark_applied, saved_jobs, undo_last
from job_finder.db.extractions import save_extraction
from job_finder.db.postings import upsert_cards
from job_finder.db.requests import open_request

AT = datetime(2026, 11, 13, 9, 0, tzinfo=timezone(timedelta(hours=1)))


@pytest.fixture
def me(db) -> int:
    return add_account(db, "Minta Anna").id


@pytest.fixture
def other(db) -> int:
    return add_account(db, "Teszt Elek").id


def _count(db, table: str) -> int:
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_add_job_saves_a_like_with_the_text(db, me):
    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    (row,) = saved_jobs(db, me)
    assert row["decision_id"] == added.decision_id
    assert row["posting_id"] == added.posting_id
    assert row["title"] == ""
    assert row["url"] == ""
    assert added_text(db, added.decision_id) == (added.posting_id, sample_ad("hu"))
    request = open_request(db, me, "job_read")
    assert request is not None and request.decision_id == added.decision_id
    posting = db.execute(
        "SELECT source, owner_id, first_seen, last_seen FROM postings WHERE id = ?",
        (added.posting_id,),
    ).fetchone()
    assert tuple(posting) == ("added", me, "2026-11-13", "2026-11-13")


def test_add_job_keeps_the_link(db, me):
    add_job(db, me, text=sample_ad("en"), link="https://example.com/job/1", at=AT)

    assert saved_jobs(db, me)[0]["url"] == "https://example.com/job/1"


def test_set_heading_only_for_the_owner(db, me, other):
    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    assert not set_heading(
        db, other, added.decision_id, title="Rendszergazda", company=None
    )
    assert set_heading(
        db, me, added.decision_id, title="Rendszergazda", company="Példa Kft."
    )
    row = saved_jobs(db, me)[0]
    assert (row["title"], row["company"]) == ("Rendszergazda", "Példa Kft.")


def test_set_heading_empty_company_is_null(db, me):
    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    set_heading(db, me, added.decision_id, title="Rendszergazda", company="  ")

    assert saved_jobs(db, me)[0]["company"] is None


def test_set_heading_refuses_a_found_job(db, me):
    upsert_cards(db, [card(1)], seen_on=AT.date(), run_id=None)
    posting_id = db.execute("SELECT id FROM postings").fetchone()[0]
    db.execute(
        "INSERT INTO decisions (profile_id, posting_id, swipe, decided_at, score,"
        " hidden, facts_source, prefs_fingerprint) VALUES (?, ?, 'like', ?, 0, 0,"
        " 'card', '')",
        (me, posting_id, AT.isoformat()),
    )
    decision_id = db.execute("SELECT id FROM decisions").fetchone()[0]

    assert not set_heading(db, me, decision_id, title="Other", company=None)
    assert remove_added(db, me, decision_id) == "unknown"


def test_remove_added_deletes_everything(db, me):
    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)
    save_extraction(
        db,
        added.posting_id,
        model="m",
        prompt_version="v",
        facts=ai_facts(),
        error=None,
        created_at=AT,
    )

    assert remove_added(db, me, added.decision_id) == "removed"

    for table in ("postings", "posting_details", "extractions", "decisions"):
        assert _count(db, table) == 0, table
    assert _count(db, "ai_requests") == 0


def test_remove_added_other_account_is_unknown(db, me, other):
    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    assert remove_added(db, other, added.decision_id) == "unknown"
    assert _count(db, "postings") == 1


def test_remove_added_refuses_applied(db, me):
    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)
    mark_applied(db, me, added.decision_id, at=AT, by="hand")

    assert remove_added(db, me, added.decision_id) == "applied"
    assert _count(db, "postings") == 1


def test_drop_orphans_after_undo(db, me):
    upsert_cards(db, [card(1)], seen_on=AT.date(), run_id=None)
    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    assert undo_last(db, me, added.decision_id)
    assert drop_orphans(db) == 1

    assert _count(db, "postings") == 1  # the found posting stays
    assert _count(db, "posting_details") == 0


# ---- Task 2: the collector, feed and dedup skip added jobs ----------------------


def test_added_job_skipped_by_collector_and_feed(db, me, other):
    from job_finder.db.details import (
        alert_detail_candidates,
        feed_detail_candidates,
        pending_details,
        refetchable_postings,
    )
    from job_finder.db.extractions import pending_extractions
    from job_finder.db.postings import (
        active_postings,
        mark_duplicates,
        recent_postings,
    )
    from job_finder.rank.feed import ranked_jobs

    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)
    # A found job with the same title, company and place, and an alert text.
    set_heading(db, me, added.decision_id, title="Rendszergazda", company="Példa Kft.")
    db.execute(
        "UPDATE postings SET location = 'Budapest', alert_text = 'x', feed_text = 'y'"
        " WHERE id = ?",
        (added.posting_id,),
    )
    upsert_cards(db, [card(1)], seen_on=AT.date(), run_id=None)
    db.execute(
        "UPDATE postings SET title = 'Rendszergazda', company = 'Példa Kft.',"
        " location = 'Budapest' WHERE owner_id IS NULL"
    )
    today = AT.date()
    since = today - timedelta(days=30)

    def ids(rows) -> set[int]:
        return {r[0] for r in rows}  # every query here has the posting id first

    assert added.posting_id not in ids(
        active_postings(db, seen_since=since, today=today)
    )
    assert added.posting_id not in ids(pending_details(db, since=since, limit=50))
    assert added.posting_id not in ids(alert_detail_candidates(db, since=since))
    assert added.posting_id not in ids(feed_detail_candidates(db, since=since))
    assert added.posting_id not in ids(refetchable_postings(db, since=since))
    assert added.posting_id not in ids(
        pending_extractions(db, prompt_version="v", limit=50)
    )
    assert added.posting_id not in ids(recent_postings(db))
    for profile_id in (me, other):
        feed = ranked_jobs(db, profile_id, [], now=AT, include_swiped=True)
        assert added.posting_id not in {j.row["id"] for j in feed.visible + feed.hidden}

    mark_duplicates(db, today=today)
    assert (
        db.execute(
            "SELECT count(*) FROM postings WHERE duplicate_of IS NOT NULL"
            " OR id IN (SELECT duplicate_of FROM postings)"
        ).fetchone()[0]
        == 0
    )


def test_added_job_stays_live(db, me):
    from job_finder.db.tailored import job_live

    added = add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    assert job_live(db, added.posting_id, now=AT + timedelta(days=30))


# ---- Final review fixes -------------------------------------------------------------


def test_swipe_reports_leave_added_jobs_out(db, me):
    from job_finder.db.decisions import all_decisions, swipe_counts

    add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    assert all_decisions(db, me) == []
    assert swipe_counts(db, me).liked == 0


def test_clearing_swipes_keeps_added_jobs(db, me):
    from job_finder.db.decisions import clear_decisions

    add_job(db, me, text=sample_ad("hu"), link=None, at=AT)

    assert clear_decisions(db, me, include_applied=True) == 0
    assert drop_orphans(db) == 0
    assert len(saved_jobs(db, me)) == 1
