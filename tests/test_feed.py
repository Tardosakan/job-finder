from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from factories import card

from job_finder.db.details import save_detail
from job_finder.db.postings import upsert_cards
from job_finder.db.runs import finish_run, start_run
from job_finder.db.searches import ensure_default_profile
from job_finder.rank.feed import current_rankings, ranked_jobs
from job_finder.rank.prefs import AdAge, Keywords, Preference
from job_finder.sources.base import AdDetail

CEST = timezone(timedelta(hours=2))
CET = timezone(timedelta(hours=1))
NOW = datetime(2026, 10, 19, 9, 0, tzinfo=CEST)
TODAY = NOW.date()

PREFS = [
    Preference("senior", "experience", Keywords(("senior",), ("title",)), "hide", 0),
    Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 2),
]


def store(db, *titles: str, run_id: int | None = None, seen_on: date = TODAY) -> None:
    start = db.execute("SELECT count(*) FROM postings").fetchone()[0] + 1
    jobs = [replace(card(n), title=t) for n, t in enumerate(titles, start=start)]
    upsert_cards(db, jobs, seen_on=seen_on, run_id=run_id)
    db.commit()


def decide(db, profile_id: int, posting_id: int, swipe: str = "pass") -> None:
    db.execute(
        "INSERT INTO decisions (profile_id, posting_id, swipe, decided_at, score,"
        " hidden, facts_source, prefs_fingerprint) VALUES (?, ?, ?, ?, 0, 0, 'card', 'x')",
        (profile_id, posting_id, swipe, NOW.isoformat()),
    )
    db.commit()


def finished_run(db, started_at: datetime) -> int:
    run_id = start_run(db, started_at=started_at)
    finish_run(
        db, run_id, finished_at=started_at, status="ok", new=0, seen=0, problems=()
    )
    return run_id


def titles(jobs) -> list[str]:
    return [job.view.title for job in jobs]


def test_feed_hides_swiped(db):
    profile = ensure_default_profile(db)
    store(db, "Rendszergazda", "Helpdesk")
    decide(db, profile, 1)
    feed = ranked_jobs(db, profile, PREFS, now=NOW)
    assert titles(feed.visible) == ["Helpdesk"]


def test_feed_swipes_of_another_profile_do_not_count(db):
    profile = ensure_default_profile(db)
    other = db.execute(
        "INSERT INTO profiles (name, created_at) VALUES ('friend', ?)",
        (NOW.isoformat(),),
    ).lastrowid
    assert other is not None
    store(db, "Rendszergazda")
    decide(db, other, 1)
    assert titles(ranked_jobs(db, profile, PREFS, now=NOW).visible) == ["Rendszergazda"]


def test_feed_all_includes_swiped(db):
    profile = ensure_default_profile(db)
    store(db, "Rendszergazda", "Helpdesk")
    decide(db, profile, 1)
    feed = ranked_jobs(db, profile, PREFS, now=NOW, include_swiped=True)
    assert sorted(titles(feed.visible)) == ["Helpdesk", "Rendszergazda"]


def test_feed_hidden_goes_to_hidden_list(db):
    profile = ensure_default_profile(db)
    store(db, "Senior Linux mérnök", "Helpdesk")
    feed = ranked_jobs(db, profile, PREFS, now=NOW)
    assert titles(feed.visible) == ["Helpdesk"]
    assert titles(feed.hidden) == ["Senior Linux mérnök"]
    assert feed.hidden[0].ranking.hidden


def test_feed_skips_closed_and_duplicates(db):
    profile = ensure_default_profile(db)
    store(db, "Closed", "Original", "Repost", "Old")
    db.execute("UPDATE postings SET closed_at = ? WHERE id = 1", (TODAY.isoformat(),))
    db.execute("UPDATE postings SET duplicate_of = 2 WHERE id = 3")
    db.execute("UPDATE postings SET last_seen = ? WHERE id = 4", ("2026-10-01",))
    db.commit()
    feed = ranked_jobs(db, profile, PREFS, now=NOW)
    assert titles(feed.visible) == ["Original"]


def test_feed_leaves_out_running_run_postings(db):
    profile = ensure_default_profile(db)
    running = start_run(db, started_at=NOW - timedelta(minutes=20))
    store(db, "Linux rendszergazda", "Senior Linux mérnök", run_id=running)
    feed = ranked_jobs(db, profile, PREFS, now=NOW)
    assert feed.visible == [] and feed.hidden == []
    assert feed.run_in_progress


def test_feed_keeps_earlier_runs_while_running(db):
    profile = ensure_default_profile(db)
    earlier = finished_run(db, NOW - timedelta(days=1))
    store(db, "Yesterday's helpdesk", run_id=earlier)
    store(db, "Older helpdesk")  # stored before first_run_id existed
    running = start_run(db, started_at=NOW - timedelta(minutes=20))
    store(db, "Today's helpdesk", run_id=running)
    feed = ranked_jobs(db, profile, PREFS, now=NOW)
    assert sorted(titles(feed.visible)) == ["Older helpdesk", "Yesterday's helpdesk"]
    assert feed.run_in_progress


def test_feed_ignores_running_run_older_than_8h(db):
    # 8 h: the night run (01:00 → about 07:00) is long by design.
    profile = ensure_default_profile(db)
    crashed = start_run(db, started_at=NOW - timedelta(hours=8, minutes=1))
    store(db, "Helpdesk", run_id=crashed)
    feed = ranked_jobs(db, profile, PREFS, now=NOW)
    assert titles(feed.visible) == ["Helpdesk"]
    assert not feed.run_in_progress


def test_feed_guard_uses_real_time_across_dst(db):
    # 25 Oct 2026, clocks go back at 03:00 CEST. Started 00:30 UTC, now 08:45 UTC:
    # 8 h 15 min, although the wall-clock times are only 7 h 15 min apart.
    profile = ensure_default_profile(db)
    crashed = start_run(db, started_at=datetime(2026, 10, 25, 2, 30, tzinfo=CEST))
    store(db, "Helpdesk", run_id=crashed, seen_on=date(2026, 10, 25))
    now = datetime(2026, 10, 25, 9, 45, tzinfo=CET)
    feed = ranked_jobs(db, profile, PREFS, now=now)
    assert titles(feed.visible) == ["Helpdesk"]
    assert not feed.run_in_progress


def test_feed_order_score_then_newest(db):
    profile = ensure_default_profile(db)
    store(db, "Old linux", seen_on=TODAY - timedelta(days=2))
    store(db, "Helpdesk", "New linux")
    feed = ranked_jobs(db, profile, PREFS, now=NOW)
    assert titles(feed.visible) == ["New linux", "Old linux", "Helpdesk"]


def test_current_rankings_include_closed_postings(db):
    store(db, "Linux admin", "Senior Linux admin")
    db.execute("UPDATE postings SET closed_at = '2026-10-18' WHERE id = 1")
    rankings = current_rankings(db, {1: TODAY, 2: TODAY}, PREFS)
    assert rankings[1].score == 2 and not rankings[1].hidden
    assert rankings[2].hidden


# Older than 5 days: -1. Cards are posted 2026-10-17, stored on TODAY (2026-10-19).
OLD_AD = Preference("old ad", "other", AdAge((5,)), "push_down", 1)


def test_feed_ranks_the_age_as_of_now(db):
    profile = ensure_default_profile(db)
    store(db, "Helpdesk")
    (fresh,) = ranked_jobs(db, profile, [OLD_AD], now=NOW, seen_days=30).visible
    later = NOW + timedelta(days=10)
    (aged,) = ranked_jobs(db, profile, [OLD_AD], now=later, seen_days=30).visible
    assert (fresh.ranking.score, aged.ranking.score) == (0, -1)


def test_feed_view_carries_the_dates(db):
    profile = ensure_default_profile(db)
    store(db, "Helpdesk")
    db.execute("UPDATE postings SET posted_on_guessed = 1")
    detail = AdDetail(
        "ad", posted_on=date(2026, 9, 1), valid_through=None, structured={}
    )
    save_detail(db, 1, detail, fetched_at=NOW)
    (job,) = ranked_jobs(db, profile, PREFS, now=NOW).visible
    view = job.view
    assert (view.posted_on, view.posted_on_guessed) == (date(2026, 10, 17), True)
    assert (view.page_posted_on, view.first_seen, view.today) == (
        date(2026, 9, 1),
        TODAY,
        TODAY,
    )


def test_current_rankings_as_of_the_given_day(db):
    store(db, "Helpdesk")
    swiped = current_rankings(db, {1: TODAY}, [OLD_AD])
    later = current_rankings(db, {1: TODAY + timedelta(days=30)}, [OLD_AD])
    assert (swiped[1].score, later[1].score) == (0, -1)


def test_an_ad_found_by_my_jobs_keyword_is_pushed_down_less(db):
    from job_finder.db.jobs import record_keywords
    from job_finder.rank.feed import active_job
    from job_finder.rank.form import job_preferences

    profile = ensure_default_profile(db)
    store(db, "Kolléga", "Könyvelő")
    record_keywords(db, "profession", "Sysadmin", ["1"])
    prefs = job_preferences(("system-administrator",))
    feed = ranked_jobs(db, profile, prefs, now=NOW)
    assert [(j.view.title, j.ranking.score) for j in feed.visible] == [
        ("Kolléga", -4),
        ("Könyvelő", -8),
    ]
    one = active_job(db, 1, prefs, now=NOW)
    assert one is not None and one.ranking.score == -4


def test_a_keyword_two_accounts_share_counts_only_in_their_feeds(db):
    # Anna and Béla both picked system administrator; Csaba picked accountant. The ad
    # their shared keyword found is pushed down less in their feeds (-4), not in his.
    from job_finder.db.accounts import add_account
    from job_finder.db.jobs import add_job, record_keywords
    from job_finder.rank.form import job_preferences

    ids = {
        name: add_account(db, name, login=f"{name}@example.com").id
        for name in ("anna", "bela", "csaba")
    }
    add_job(db, ids["anna"], "system-administrator")
    add_job(db, ids["bela"], "system-administrator")
    add_job(db, ids["csaba"], "accountant")
    store(db, "Kolléga")
    record_keywords(db, "profession", "Sysadmin", ["1"])
    picked = {"anna": "system-administrator", "bela": "system-administrator"}
    scores = {}
    for name, profile in ids.items():
        prefs = job_preferences((picked.get(name, "accountant"),))
        feed = ranked_jobs(db, profile, prefs, now=NOW)
        scores[name] = [j.ranking.score for j in feed.visible]
    assert scores == {"anna": [-4], "bela": [-4], "csaba": [-8]}
