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
    upsert_cards(db, [job], seen_on=date(2026, 10, 18))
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
