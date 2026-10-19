from dataclasses import replace
from datetime import date

from factories import card

from job_finder.db.postings import mark_reposts, upsert_cards


def add(
    db,
    n: int,
    *,
    title="IT biztonsági szakértő",
    company: str | None = "Példa Zrt.",
    location="Budapest",
    posted_on=date(2026, 10, 17),
) -> int:
    job = replace(
        card(n), title=title, company=company, location=location, posted_on=posted_on
    )
    upsert_cards(db, [job], seen_on=date(2026, 10, 18), run_id=None)
    return db.execute(
        "SELECT id FROM postings WHERE source_id = ?", (str(n),)
    ).fetchone()[0]


def duplicate_of(db, posting_id: int) -> int | None:
    return db.execute(
        "SELECT duplicate_of FROM postings WHERE id = ?", (posting_id,)
    ).fetchone()[0]


def test_repost_two_minutes_apart_marked(db):
    first = add(db, 3029244)
    second = add(db, 3029265)
    assert mark_reposts(db) == 1
    assert duplicate_of(db, second) == first
    assert duplicate_of(db, first) is None


def test_case_and_accent_case_folded(db):
    first = add(db, 1, title="IT BIZTONSÁGI SZAKÉRTŐ", company="PÉLDA ZRT.")
    second = add(db, 2, title="IT  biztonsági szakértő")
    assert mark_reposts(db) == 1
    assert duplicate_of(db, second) == first


def test_canonical_is_the_earliest_posted(db):
    later = add(db, 1, posted_on=date(2026, 10, 17))
    earlier = add(db, 2, posted_on=date(2026, 10, 15))
    assert mark_reposts(db) == 1
    assert duplicate_of(db, later) == earlier


def test_different_company_not_marked(db):
    add(db, 1)
    add(db, 2, company="Másik Kft.")
    assert mark_reposts(db) == 0


def test_thirty_days_apart_not_marked(db):
    add(db, 1, posted_on=date(2026, 9, 17))
    add(db, 2, posted_on=date(2026, 10, 17))
    assert mark_reposts(db) == 0


def test_missing_company_never_marked(db):
    add(db, 1, company=None)
    add(db, 2, company=None)
    assert mark_reposts(db) == 0


def test_second_call_marks_nothing(db):
    add(db, 1)
    add(db, 2)
    assert mark_reposts(db) == 1
    assert mark_reposts(db) == 0


def seen(db, posting_id: int, day: date) -> None:
    db.execute(
        "UPDATE postings SET last_seen = ? WHERE id = ?", (day.isoformat(), posting_id)
    )


def test_repost_promoted_when_original_closed(db):
    first = add(db, 1, posted_on=date(2026, 10, 15))
    repost = add(db, 2, posted_on=date(2026, 10, 17))
    mark_reposts(db)
    db.execute("UPDATE postings SET closed_at = '2026-10-19' WHERE id = ?", (first,))
    mark_reposts(db)
    assert duplicate_of(db, repost) is None
    assert duplicate_of(db, first) == repost


def test_repost_promoted_when_original_no_longer_seen(db):
    # Review finding: the old ad drops out of the searches; only the repost is live.
    first = add(db, 1, posted_on=date(2026, 10, 15))
    repost = add(db, 2, posted_on=date(2026, 10, 17))
    mark_reposts(db)
    seen(db, repost, date(2026, 10, 20))
    mark_reposts(db)
    assert duplicate_of(db, repost) is None
    assert duplicate_of(db, first) == repost


def test_newest_repost_promoted_and_others_repointed(db):
    first = add(db, 1, posted_on=date(2026, 10, 15))
    second = add(db, 2, posted_on=date(2026, 10, 16))
    third = add(db, 3, posted_on=date(2026, 10, 17))
    mark_reposts(db)
    seen(db, second, date(2026, 10, 20))
    seen(db, third, date(2026, 10, 21))
    mark_reposts(db)
    assert duplicate_of(db, third) is None
    assert (duplicate_of(db, first), duplicate_of(db, second)) == (third, third)


def test_original_still_seen_stays_canonical(db):
    first = add(db, 1, posted_on=date(2026, 10, 15))
    repost = add(db, 2, posted_on=date(2026, 10, 17))
    mark_reposts(db)
    assert mark_reposts(db) == 0
    assert (duplicate_of(db, first), duplicate_of(db, repost)) == (None, first)
