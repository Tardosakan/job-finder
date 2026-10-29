"""Collectors without saved searches (alert inboxes) in a collect run."""

import json
from collections.abc import Iterator, Sequence
from dataclasses import replace

from factories import card
from test_adapters import NOW, FakeCollector, add
from test_sources_cli import requested, settings, with_searches  # noqa: F401

from job_finder import cli
from job_finder.db.connection import connect
from job_finder.db.decisions import add_decision
from job_finder.db.postings import upsert_cards
from job_finder.db.searches import ensure_default_profile
from job_finder.pipeline import run_collect
from job_finder.rank.ranker import Ranking
from job_finder.sources.base import Application, SearchOutcome, Terms


class FakeAlerts:
    name = "email"
    searched = False

    def __init__(self, ids: list[int], *, crash_after_first: bool = False) -> None:
        self.ids = ids
        self.crash_after_first = crash_after_first
        self.calls: list[list[tuple[str, int]]] = []

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        self.calls.append(list(searches))
        cards = [
            replace(
                card(n),
                url=f"https://www.profession.hu/allas/{n}",
                location="alert place",
                from_alert=True,
                alert_text=f"alert {n}",
            )
            for n in self.ids
        ]
        yield SearchOutcome("email", "TOP 5 · 10-20 07:00", 1, cards, 0)
        if self.crash_after_first:
            raise ConnectionError("mailbox gone")


def _postings(db) -> list:
    return db.execute("SELECT * FROM postings ORDER BY source_id").fetchall()


def test_alert_collector_runs_without_saved_searches(db) -> None:
    alerts = FakeAlerts([1, 2])
    report = run_collect(db, {"email": alerts}, now=NOW)
    assert alerts.calls == [[]]
    assert report.status == "ok"
    assert (report.new_postings, len(_postings(db))) == (2, 2)
    assert [o.keyword for o in report.outcomes] == ["TOP 5 · 10-20 07:00"]


def test_scraped_card_wins_in_one_run(db) -> None:
    add(db, "profession", "helpdesk")
    scraped = FakeCollector("profession", [1])
    # The alert source comes first in the mapping: searched sources still run first.
    report = run_collect(db, {"email": FakeAlerts([1]), "profession": scraped}, now=NOW)
    (row,) = _postings(db)
    assert row["url"] == "https://www.profession.hu/allas/x-1"
    # One job counts once per run: the email's copy of it is skipped.
    assert (row["location"], row["alert_text"]) == (None, None)
    assert (report.new_postings, report.seen_postings) == (1, 0)
    assert [o.source for o in report.outcomes] == ["profession", "email"]


def test_only_alert_collector_is_not_a_failed_run(db) -> None:
    add(db, "profession", "helpdesk", "it support")  # their source is off
    report = run_collect(db, {"email": FakeAlerts([1])}, now=NOW, off={"profession"})
    assert report.status == "ok", report.problems
    assert report.problems == []


def test_no_sources_and_no_searches_still_says_so(db) -> None:
    report = run_collect(db, {}, now=NOW)
    assert report.status == "failed"
    assert "No saved searches" in report.problems[0].message


def test_alert_email_with_no_jobs_warns(db) -> None:
    report = run_collect(db, {"email": FakeAlerts([])}, now=NOW)
    assert report.status != "ok"
    assert any("TOP 5" in p.message or "0 jobs" in p.message for p in report.problems)


def test_run_sources_recorded(db) -> None:
    add(db, "profession", "helpdesk")
    terms = {
        "profession": ("profession.hu", Terms("forbidden by ÁSZF VI.1", True)),
        "email": ("email alerts", Terms("own inbox", False)),
        "unused": ("unused", Terms("official API", False)),
    }
    sources = {"profession": FakeCollector("profession", [1]), "email": FakeAlerts([2])}
    report = run_collect(db, sources, now=NOW, terms=terms)
    rows = db.execute(
        "SELECT source, terms_status, forbidden FROM run_sources WHERE run_id = ?"
        " ORDER BY source",
        (report.run_id,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("email", "own inbox", 0),
        ("profession", "forbidden by ÁSZF VI.1", 1),
    ]


def test_crash_after_store_rereads_without_duplicates(db) -> None:
    first = run_collect(db, {"email": FakeAlerts([1], crash_after_first=True)}, now=NOW)
    assert first.new_postings == 1
    assert first.outcomes[-1].error is not None
    assert first.outcomes[-1].error.startswith("crashed: ConnectionError")
    second = run_collect(db, {"email": FakeAlerts([1])}, now=NOW)
    assert (second.new_postings, second.seen_postings) == (0, 1)
    assert len(_postings(db)) == 1


EMAIL_ON = '[sources.email]\nuser = "alerts@example.com"\n'


def test_collect_without_imap_password_exits_2(tmp_path, capsys, monkeypatch) -> None:
    monkeypatch.delenv("JOB_FINDER_IMAP_PASSWORD", raising=False)
    s = settings(tmp_path, EMAIL_ON)
    assert cli.main(["collect", "--no-enrich"], settings=s) == 2
    assert "JOB_FINDER_IMAP_PASSWORD" in capsys.readouterr().err


def test_collect_records_the_sources_that_ran(
    tmp_path,
    capsys,
    monkeypatch,
    requested,  # noqa: F811
) -> None:
    monkeypatch.setenv("JOB_FINDER_IMAP_PASSWORD", "pw")
    monkeypatch.setattr(
        "job_finder.sources.email_alerts.ImapMailbox",
        lambda host, user, password: (_ for _ in ()).throw(OSError("no network")),
    )
    s = with_searches(
        settings(tmp_path, "[sources.profession]\nenabled = true\n" + EMAIL_ON),
        capsys,
        "helpdesk",
    )
    cli.main(["collect", "--no-enrich"], settings=s)
    conn = connect(s.db_path)
    rows = conn.execute(
        "SELECT source, display_name, terms_status FROM run_sources ORDER BY source"
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("email", "email alerts", "own inbox"),
        ("profession", "profession.hu", "forbidden by ÁSZF VI.1"),
    ]
    inbox = conn.execute(
        "SELECT error FROM run_searches WHERE source = 'email'"
    ).fetchone()
    assert "no network" in inbox["error"]
    problems = json.loads(conn.execute("SELECT problems FROM runs").fetchone()[0])
    assert any("no network" in p["message"] for p in problems)


class FakeConfirmations:
    name = "email"
    searched = False

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        sent = NOW()
        found = Application("me@example.com", "Job 1", "Példa Zrt.", sent)
        yield SearchOutcome("email", "applied", 1, [], 0, applications=(found,))


def test_collect_marks_applied(db) -> None:
    profile = ensure_default_profile(db)
    upsert_cards(
        db, [replace(card(1), company="Példa Zrt.")], seen_on=NOW().date(), run_id=None
    )
    decision = add_decision(
        db, profile, 1, "like", Ranking(0, False, ()), "ai", "fp", at=NOW()
    )
    db.commit()
    owners = {"me@example.com": "default"}
    report = run_collect(db, {"email": FakeConfirmations()}, now=NOW, owners=owners)
    assert report.applied == 1
    assert report.status == "ok"
    row = db.execute("SELECT applied_at FROM decisions WHERE id = ?", (decision,))
    assert row.fetchone()[0] is not None
