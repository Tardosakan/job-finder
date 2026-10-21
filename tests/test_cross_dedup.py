"""The same job on two sites is one posting; a swipe on either covers both."""

from dataclasses import replace
from datetime import date, timedelta

import pytest
from factories import card
from test_decisions import AT, RANKING
from test_enrich import NOW, SINCE
from test_extract_run import FACTS, ScriptedExtractor

from job_finder.db.decisions import add_decision, decided_posting_ids
from job_finder.db.postings import mark_duplicates, upsert_cards
from job_finder.db.runs import start_run
from job_finder.db.searches import ensure_default_profile
from job_finder.enrich import run_enrich

TODAY = date(2026, 10, 18)
TITLE = "Technical Support Engineer"


def add(
    db,
    source: str,
    n: int,
    *,
    company: str | None = "Gravity R&D Zrt.",
    title: str = TITLE,
    location: str | None = "Budapest XIII. kerület",
    seen: date = TODAY,
    first_seen: date | None = None,
    feed: bool = False,
    alert: bool = False,
) -> int:
    job = replace(
        card(n),
        source=source,
        source_id=f"{source}-{n}",
        title=title,
        company=company,
        location=location,
        posted_on=None,
        feed_text="The full ad." if feed else None,
        alert_text="From the email." if alert else None,
    )
    upsert_cards(db, [job], seen_on=first_seen or seen, run_id=None)
    if first_seen:
        upsert_cards(db, [job], seen_on=seen, run_id=None)
    db.commit()
    return db.execute(
        "SELECT id FROM postings WHERE source_id = ?", (f"{source}-{n}",)
    ).fetchone()[0]


def duplicate_of(db, posting_id: int) -> int | None:
    return db.execute(
        "SELECT duplicate_of FROM postings WHERE id = ?", (posting_id,)
    ).fetchone()[0]


def test_cross_source_pair_is_one_posting(db):
    site = add(db, "profession", 1, alert=True, seen=TODAY - timedelta(days=1))
    board = add(
        db, "greenhouse", 2, company="Gravity", location="Budapest, Hungary", feed=True
    )
    extractor = ScriptedExtractor(FACTS)
    run_enrich(
        db,
        start_run(db, started_at=NOW()),
        {},
        extractor,
        now=NOW,
        since=SINCE,
        max_details=50,
    )
    # The board's own posting is canonical, though the site's was seen first.
    assert duplicate_of(db, site) == board
    assert duplicate_of(db, board) is None
    assert [i.text for i in extractor.inputs] == ["The full ad."]  # dup never read


def test_without_a_feed_the_first_seen_stays_canonical(db):
    first = add(db, "profession", 1, seen=TODAY - timedelta(days=2))
    later = add(db, "othersite", 2)
    assert mark_duplicates(db, today=TODAY) == 1
    assert (duplicate_of(db, first), duplicate_of(db, later)) == (None, first)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Example Kft.", "EXAMPLE Ltd"),
        ("Example Hungary Kft.", "Example"),
        ("Example Magyarország Zrt.", "example, inc."),
        ("Gravity", "Gravity R&D Zrt."),
    ],
)
def test_legal_forms_ignored(db, one, other):
    a = add(db, "profession", 1, company=one)
    b = add(db, "greenhouse", 2, company=other, feed=True)
    mark_duplicates(db, today=TODAY)
    assert duplicate_of(db, a) == b


@pytest.mark.parametrize(
    ("one", "other"),
    [("Example Kft.", "Examples Kft."), ("Kft.", "Kft."), ("Alpha Beta", "Beta")],
)
def test_different_company_is_not_a_pair(db, one, other):
    add(db, "profession", 1, company=one)
    add(db, "greenhouse", 2, company=other, feed=True)
    assert mark_duplicates(db, today=TODAY) == 0


def test_different_title_is_not_a_pair(db):
    add(db, "profession", 1, title="Rendszergazda")
    add(db, "greenhouse", 2, title="System Administrator", feed=True)  # known miss
    assert mark_duplicates(db, today=TODAY) == 0


def test_title_case_and_spaces_are_folded(db):
    a = add(db, "profession", 1, title="TECHNICAL  support engineer")
    b = add(db, "greenhouse", 2, feed=True)
    mark_duplicates(db, today=TODAY)
    assert duplicate_of(db, a) == b


def test_different_place_is_not_a_pair(db):
    add(db, "profession", 1, location="Debrecen")
    add(db, "greenhouse", 2, location="Budapest, Hungary", feed=True)
    assert mark_duplicates(db, today=TODAY) == 0


@pytest.mark.parametrize("place", [None, "Remote - EMEA", "1134 Budapest, Példa u. 1."])
def test_remote_unknown_or_same_settlement_pairs(db, place):
    a = add(db, "profession", 1, location=place)
    b = add(db, "greenhouse", 2, location="Budapest, Hungary", feed=True)
    mark_duplicates(db, today=TODAY)
    assert duplicate_of(db, a) == b


def test_closed_posting_is_not_paired(db):
    a = add(db, "profession", 1)
    add(db, "greenhouse", 2, feed=True)
    db.execute("UPDATE postings SET closed_at = ? WHERE id = ?", ("2026-10-17", a))
    assert mark_duplicates(db, today=TODAY) == 0


def test_posting_not_seen_for_a_week_is_not_paired(db):
    add(db, "profession", 1, seen=TODAY - timedelta(days=8))
    add(db, "greenhouse", 2, feed=True)
    assert mark_duplicates(db, today=TODAY) == 0


def test_same_site_reposts_follow_the_new_canonical(db):
    original = add(db, "profession", 1, seen=TODAY - timedelta(days=1))
    repost = add(db, "profession", 2)
    board = add(db, "greenhouse", 3, feed=True)
    mark_duplicates(db, today=TODAY)
    assert duplicate_of(db, original) == board
    assert duplicate_of(db, repost) == board
    assert duplicate_of(db, board) is None


def test_running_twice_changes_nothing(db):
    add(db, "profession", 1)
    add(db, "greenhouse", 2, feed=True)
    assert mark_duplicates(db, today=TODAY) == 1
    assert mark_duplicates(db, today=TODAY) == 0


def _swipe(db, posting_id: int) -> int:
    profile = ensure_default_profile(db)
    add_decision(db, profile, posting_id, "pass", RANKING, "card", "fp", at=AT)
    return profile


def test_swipe_on_duplicate_hides_canonical(db):
    site = add(db, "profession", 1)
    board = add(db, "greenhouse", 2, feed=True)
    profile = _swipe(db, site)  # swiped before the pair was found
    mark_duplicates(db, today=TODAY)
    assert decided_posting_ids(db, profile) >= {site, board}


def test_swipe_on_canonical_hides_duplicate(db):
    site = add(db, "profession", 1)
    board = add(db, "greenhouse", 2, feed=True)
    mark_duplicates(db, today=TODAY)
    profile = _swipe(db, board)
    assert decided_posting_ids(db, profile) == {site, board}


def test_swipe_covers_only_its_own_group(db):
    site = add(db, "profession", 1)
    other = add(db, "profession", 2, title="Something else")
    profile = _swipe(db, site)
    assert decided_posting_ids(db, profile) == {site}
    assert other not in decided_posting_ids(db, profile)


def test_one_missed_board_read_keeps_the_board_canonical(db):
    board = add(db, "greenhouse", 2, feed=True, seen=TODAY - timedelta(days=1))
    site = add(db, "profession", 1, seen=TODAY - timedelta(days=1))
    mark_duplicates(db, today=TODAY - timedelta(days=1))
    add(db, "profession", 1, seen=TODAY)  # the board's read failed today
    mark_duplicates(db, today=TODAY)
    assert (duplicate_of(db, site), duplicate_of(db, board)) == (board, None)


def test_board_gone_for_a_week_hands_over_to_the_site(db):
    board = add(db, "greenhouse", 2, feed=True, seen=TODAY - timedelta(days=9))
    site = add(db, "profession", 1, seen=TODAY - timedelta(days=9))
    mark_duplicates(db, today=TODAY - timedelta(days=9))
    add(db, "profession", 1, seen=TODAY)
    mark_duplicates(db, today=TODAY)
    assert (duplicate_of(db, site), duplicate_of(db, board)) == (None, site)
