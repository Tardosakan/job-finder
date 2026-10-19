from datetime import date, datetime, timedelta, timezone

from factories import card

from job_finder.db.details import (
    MAX_DETAIL_ATTEMPTS,
    get_detail,
    mark_closed,
    pending_details,
    save_detail,
    save_detail_failure,
)
from job_finder.db.postings import upsert_cards
from job_finder.sources.base import AdDetail

AT = datetime(2026, 10, 18, 7, 5, tzinfo=timezone(timedelta(hours=2)))
SINCE = date(2026, 10, 4)
DETAIL = AdDetail(
    text="Feladatok\nTesztelés.",
    posted_on=date(2026, 10, 15),
    valid_through=date(2026, 11, 15),
    structured={"company": "Példa Kft."},
)


def add(db, *numbers: int, seen_on: date = date(2026, 10, 18)) -> list[int]:
    upsert_cards(db, [card(n) for n in numbers], seen_on=seen_on, run_id=None)
    db.commit()
    return [
        db.execute("SELECT id FROM postings WHERE source_id = ?", (str(n),)).fetchone()[
            0
        ]
        for n in numbers
    ]


def pending_ids(db, **kwargs) -> list[int]:
    return [
        row["id"]
        for row in pending_details(db, since=SINCE, limit=kwargs.get("limit", 50))
    ]


def test_migration_2_tables_exist(db):
    assert db.execute("PRAGMA user_version").fetchone()[0] >= 2
    tables = {
        r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert {"posting_details", "extractions", "ai_calls"} <= tables
    columns = {r[1] for r in db.execute("PRAGMA table_info(runs)")}
    assert {"ads_fetched", "ads_failed", "facts_extracted", "facts_failed"} <= columns


def test_new_posting_is_pending(db):
    (pid,) = add(db, 1)
    rows = pending_details(db, since=SINCE, limit=10)
    assert [r["id"] for r in rows] == [pid]
    assert rows[0]["url"] == "https://www.profession.hu/allas/x-1"
    assert rows[0]["source"] == "profession"


def test_saved_detail_not_pending_and_readable(db):
    (pid,) = add(db, 1)
    save_detail(db, pid, DETAIL, fetched_at=AT)
    assert pending_ids(db) == []
    row = get_detail(db, pid)
    assert row is not None
    assert row["status"] == "ok"
    assert row["text"] == DETAIL.text
    assert row["posted_on"] == "2026-10-15"
    assert row["valid_through"] == "2026-11-15"
    assert row["structured"] == '{"company": "Példa Kft."}'


def test_failed_detail_stops_being_pending_after_three_attempts(db):
    (pid,) = add(db, 1)
    for attempt in range(1, MAX_DETAIL_ATTEMPTS + 1):
        assert pending_ids(db) == [pid]
        save_detail_failure(db, pid, "AdParseError: no JobPosting", fetched_at=AT)
        row = get_detail(db, pid)
        assert row is not None
        assert (row["status"], row["attempts"]) == ("failed", attempt)
    assert pending_ids(db) == []


def test_success_after_failure_overwrites(db):
    (pid,) = add(db, 1)
    save_detail_failure(db, pid, "FetchError: HTTP 502", fetched_at=AT)
    save_detail(db, pid, DETAIL, fetched_at=AT)
    row = get_detail(db, pid)
    assert row is not None
    assert (row["status"], row["error"], row["attempts"]) == ("ok", None, 2)


def test_closed_duplicate_and_old_postings_not_pending(db):
    closed, duplicate, fresh = add(db, 1, 2, 3)
    (old,) = add(db, 4, seen_on=date(2026, 9, 1))
    mark_closed(db, closed, closed_on=date(2026, 10, 18))
    db.execute("UPDATE postings SET duplicate_of = ? WHERE id = ?", (fresh, duplicate))
    assert pending_ids(db) == [fresh]
    assert old not in pending_ids(db)
    assert (
        db.execute("SELECT closed_at FROM postings WHERE id = ?", (closed,)).fetchone()[
            0
        ]
        == "2026-10-18"
    )


def test_limit_and_newest_first(db):
    older = add(db, 1, seen_on=date(2026, 10, 16))
    newer = add(db, 2, 3, seen_on=date(2026, 10, 18))
    assert pending_ids(db) == newer + older
    assert pending_ids(db, limit=2) == newer


def test_forget_ad_texts_only_open_recent_canonical(db):
    from job_finder.db.details import forget_ad_texts

    recent, closed, duplicate = add(db, 1, 2, 3)
    (old,) = add(db, 4, seen_on=date(2026, 9, 1))
    for pid in (recent, closed, duplicate, old):
        save_detail(db, pid, DETAIL, fetched_at=AT)
    mark_closed(db, closed, closed_on=date(2026, 10, 18))
    db.execute("UPDATE postings SET duplicate_of = ? WHERE id = ?", (recent, duplicate))

    assert forget_ad_texts(db, since=SINCE) == 1
    assert get_detail(db, recent) is None
    assert pending_ids(db) == [recent]
    for kept in (closed, duplicate, old):  # never re-fetched, so never forgotten
        assert get_detail(db, kept) is not None


def test_forget_ad_texts_keeps_given_postings(db):
    from job_finder.db.details import forget_ad_texts

    hidden, normal = add(db, 1, 2)
    for pid in (hidden, normal):
        save_detail(db, pid, DETAIL, fetched_at=AT)
    assert forget_ad_texts(db, since=SINCE, keep={hidden}) == 1
    assert get_detail(db, hidden) is not None
    assert get_detail(db, normal) is None
