"""The place filter runs for every source before storing; quiet boards warn."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from factories import FakeFetcher, card
from test_pipeline import add, returning
from test_profession_alert import _html as alert_html
from test_sources_cli import requested, settings, with_searches  # noqa: F401

from job_finder import cli
from job_finder.db.runs import record_search, start_run
from job_finder.health import quiet_boards
from job_finder.pipeline import run_collect
from job_finder.sources import lever
from job_finder.sources.ats import BoardCollector
from job_finder.sources.base import SearchOutcome, Terms
from job_finder.sources.places import DEFAULT_RULE, PlaceRule
from job_finder.sources.profession import parse_search_page
from job_finder.sources.profession_alert import parse_alert
from job_finder.sources.registry import Board

BUDAPEST = timezone(timedelta(hours=2))
FIXTURES = Path(__file__).parent / "fixtures"
LEVER_URL = "https://api.lever.co/v0/postings/{}?mode=json"
TODAY = date(2026, 10, 21)


def NOW() -> datetime:
    return datetime(2026, 10, 21, 7, 0, tzinfo=BUDAPEST)


def lever_board(name: str, postings: list[dict]) -> BoardCollector:
    fetcher = FakeFetcher({LEVER_URL.format(name): (200, json.dumps(postings))})
    return BoardCollector(
        "lever", [Board("lever", name, None)], lever.read_board, fetcher
    )


def fixture_postings() -> list[dict]:
    return json.loads((FIXTURES / "ats" / "lever_postings.json").read_text("utf-8"))


def stored(db) -> dict[str, int]:
    return {
        r["source_id"]: r["place_unclear"]
        for r in db.execute("SELECT source_id, place_unclear FROM postings")
    }


def test_outside_jobs_are_never_stored(db):
    template = fixture_postings()
    hungary, berlin = template[0], template[1]
    postings = [
        {**(hungary if n < 27 else berlin), "id": f"job-{n}"} for n in range(900)
    ]
    report = run_collect(db, {"lever": lever_board("veeva", postings)}, now=NOW)
    assert report.new_postings == 27
    assert len(stored(db)) == 27
    row = db.execute(
        "SELECT cards_parsed, cards_outside FROM run_searches WHERE keyword = 'veeva'"
    ).fetchone()
    assert tuple(row) == (900, 873)
    assert report.status == "ok"


def test_default_filter_keeps_profession_cards(db):
    html = (FIXTURES / "profession" / "search_page.html").read_text("utf-8")
    cards = parse_search_page(html, today=TODAY).cards
    assert cards and all(c.place and c.place.countries == {"HU"} for c in cards)

    class Profession:
        name = "profession"

        def search(self, keyword: str, max_pages: int) -> SearchOutcome:
            return SearchOutcome("profession", keyword, 1, cards, 0)

    add(db, "helpdesk")
    run_collect(db, {"profession": Profession()}, now=NOW)
    assert set(stored(db)) == {c.source_id for c in cards}
    assert set(stored(db).values()) == {0}


def test_alert_cards_state_hungary():
    cards = parse_alert(alert_html("search_alert.eml"), TODAY).cards
    assert cards and all(c.place and c.place.countries == {"HU"} for c in cards)


def test_unclear_is_marked(db):
    run_collect(db, {"lever": lever_board("example", fixture_postings())}, now=NOW)
    ids = "example:00000000-0000-4000-8000-00000000000{}".format
    # Budapest and "Remote - EMEA" kept; plain "Remote" kept and marked; Berlin and
    # "Remote US" dropped.
    assert stored(db) == {ids(1): 0, ids(4): 0, ids(5): 1}
    outside = db.execute("SELECT cards_outside FROM run_searches").fetchone()[0]
    assert outside == 2


def test_any_profile_keeps(db):
    rules = [DEFAULT_RULE, PlaceRule(frozenset({"DE"}), ())]
    sources = {"lever": lever_board("example", fixture_postings())}
    run_collect(db, sources, now=NOW, rules=rules)
    ids = "example:00000000-0000-4000-8000-00000000000{}".format
    # Berlin is the second profile's; plain "Remote" is unclear for both.
    assert stored(db) == {ids(1): 0, ids(2): 0, ids(4): 0, ids(5): 1}


def test_empty_board_is_not_a_layout_failure(db):
    sources = {"lever": lever_board("kinsta", [])}
    report = run_collect(db, sources, now=NOW)
    assert report.status == "ok", report.problems


def test_empty_profession_search_still_fails(db):
    add(db, "helpdesk")
    report = run_collect(db, {"profession": returning({"helpdesk": []})}, now=NOW)
    assert report.status == "failed"  # unchanged: a site page without cards


def _run(
    db, day: date, cards: int, *, source: str = "teamtailor", board: str = "lensa"
) -> None:
    run_id = start_run(db, started_at=datetime(day.year, day.month, day.day, 7))
    outcome = SearchOutcome(source, board, 1, [card(n) for n in range(cards)], 0)
    record_search(db, run_id, outcome)


def test_quiet_board_warns_after_14_days(db):
    for days_ago in range(20, -1, -1):
        _run(db, TODAY - timedelta(days=days_ago), 3 if days_ago > 14 else 0)
    problems = quiet_boards(db, TODAY, {("teamtailor", "lensa")})
    assert [(p.level, p.message) for p in problems] == [
        (
            "warning",
            "no jobs on teamtailor/lensa for 14 days: check the name or unfollow",
        )
    ]
    assert quiet_boards(db, TODAY, {("teamtailor", "other")}) == []  # only these


def test_board_with_one_job_in_14_days_is_not_quiet(db):
    for days_ago in range(20, -1, -1):
        _run(db, TODAY - timedelta(days=days_ago), 1 if days_ago == 5 else 0)
    assert quiet_boards(db, TODAY, {("teamtailor", "lensa")}) == []


def test_new_board_is_not_quiet_yet(db):
    for days_ago in range(5, -1, -1):
        _run(db, TODAY - timedelta(days=days_ago), 0)
    assert quiet_boards(db, TODAY, {("teamtailor", "lensa")}) == []


def test_too_few_runs_is_not_quiet(db):
    for days_ago in (20, 10, 0):
        _run(db, TODAY - timedelta(days=days_ago), 0)
    assert quiet_boards(db, TODAY, {("teamtailor", "lensa")}) == []


def test_quiet_board_warning_reaches_the_run(db):
    for days_ago in range(20, 0, -1):
        _run(db, TODAY - timedelta(days=days_ago), 0, source="lever", board="kinsta")
    report = run_collect(db, {"lever": lever_board("kinsta", [])}, now=NOW)
    assert report.status == "warning"
    assert [p.message for p in report.problems] == [
        "no jobs on lever/kinsta for 14 days: check the name or unfollow"
    ]


def test_ats_run_records_terms(db):
    terms = {"lever": ("Lever", Terms("official public API", False))}
    report = run_collect(
        db, {"lever": lever_board("example", fixture_postings())}, now=NOW, terms=terms
    )
    row = db.execute(
        "SELECT source, display_name, terms_status, forbidden FROM run_sources"
        " WHERE run_id = ?",
        (report.run_id,),
    ).fetchone()
    assert tuple(row) == ("lever", "Lever", "official public API", 0)


def test_cli_off_ats_is_not_requested_and_profile_rule_applies(
    tmp_path,
    capsys,
    requested,  # noqa: F811
):
    toml = (
        "[sources.profession]\nenabled = true\n"
        "[sources.lever]\nenabled = false\n"
        '[profiles.default]\ncountries = ["AT"]\n'
        '[profiles.default.follow]\nlever = ["veeva"]\n'
    )
    s = with_searches(settings(tmp_path, toml), capsys, "helpdesk")
    cli.main(["collect", "--no-enrich"], settings=s)
    out = capsys.readouterr().out
    assert requested and not any("lever" in u for u in requested)
    assert "sources.toml" not in out.replace("is on in sources.toml", "")
    # The profile wants Austria only: every profession.hu card is outside.
    assert "New jobs: 0" in out


def test_runs_shows_the_outside_count(tmp_path, capsys):
    s = settings(tmp_path, None)
    cli.main(["init"], settings=s)
    from job_finder.db import open_db

    conn = open_db(s.db_path)
    try:
        run_collect(
            conn, {"lever": lever_board("example", fixture_postings())}, now=NOW
        )
    finally:
        conn.close()
    capsys.readouterr()
    assert cli.main(["runs"], settings=s) == 0
    assert "outside 2" in capsys.readouterr().out


def test_unfollowed_board_stops_warning(db):
    for days_ago in range(20, 0, -1):
        _run(db, TODAY - timedelta(days=days_ago), 0, source="lever", board="gone")
    report = run_collect(
        db, {"lever": lever_board("kinsta", [{**fixture_postings()[0]}])}, now=NOW
    )
    assert not any("gone" in p.message for p in report.problems)
