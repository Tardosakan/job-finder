from pathlib import Path

import pytest
from factories import card

from job_finder import cli
from job_finder.config import Settings
from job_finder.sources.base import AdDetail, SearchOutcome


def settings(tmp_path: Path, webhook: str | None = None) -> Settings:
    return Settings(
        db_path=tmp_path / "jobs.db",
        log_dir=tmp_path / "logs",
        request_interval=5.0,
        retry_wait=30.0,
        discord_webhook_url=webhook,
    )


class FakeSource:
    name = "profession"

    def __init__(self, cards: int) -> None:
        self.cards = cards

    def search(self, keyword: str, max_pages: int) -> SearchOutcome:
        return SearchOutcome(
            "profession", keyword, 1, [card(n) for n in range(self.cards)], 0
        )


def test_init_example_adds_twelve_searches_once(tmp_path, capsys):
    s = settings(tmp_path)
    assert cli.main(["init", "--example"], settings=s) == 0
    assert "Added 12 example searches." in capsys.readouterr().out
    assert cli.main(["init", "--example"], settings=s) == 0
    assert "Added 0 example searches." in capsys.readouterr().out


def test_search_add_list_remove(tmp_path, capsys):
    s = settings(tmp_path)
    assert cli.main(["search", "add", "it support", "--pages", "3"], settings=s) == 0
    capsys.readouterr()
    assert cli.main(["search", "list"], settings=s) == 0
    listing = capsys.readouterr().out
    assert "it support" in listing and "3" in listing
    search_id = listing.split("\n")[1].split()[0]
    assert cli.main(["search", "remove", search_id], settings=s) == 0
    capsys.readouterr()
    cli.main(["search", "list"], settings=s)
    assert "it support" not in capsys.readouterr().out


def test_search_add_rejects_bad_pages(tmp_path, capsys):
    assert (
        cli.main(
            ["search", "add", "helpdesk", "--pages", "9"], settings=settings(tmp_path)
        )
        == 2
    )
    assert "between 1 and 5" in capsys.readouterr().err


def test_search_remove_unknown_id(tmp_path):
    assert cli.main(["search", "remove", "99"], settings=settings(tmp_path)) == 2


def test_collect_exit_code_follows_status(tmp_path):
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    assert cli.main(["collect"], settings=s, sources={"profession": FakeSource(3)}) == 0
    assert cli.main(["collect"], settings=s, sources={"profession": FakeSource(0)}) == 1


def test_collect_alerts_only_when_not_ok(tmp_path, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(
        cli, "send_discord", lambda url, text, *, client: calls.append(text) or True
    )
    s = settings(tmp_path, webhook="https://discord.example/hook")
    cli.main(["search", "add", "helpdesk"], settings=s)
    cli.main(["collect"], settings=s, sources={"profession": FakeSource(3)})
    assert calls == []
    cli.main(["collect"], settings=s, sources={"profession": FakeSource(0)})
    assert len(calls) == 1 and "FAILED" in calls[0]


def test_collect_writes_log_file(tmp_path):
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    cli.main(["collect"], settings=s, sources={"profession": FakeSource(1)})
    assert (tmp_path / "logs" / "job-finder.log").read_text("utf-8")


def test_jobs_lists_new_postings(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    cli.main(["collect"], settings=s, sources={"profession": FakeSource(2)})
    capsys.readouterr()
    assert cli.main(["jobs", "--limit", "5"], settings=s) == 0
    out = capsys.readouterr().out
    assert "Job 0" in out and "Job 1" in out


def test_runs_lists_recent_runs(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(
        ["collect"], settings=s, sources={"profession": FakeSource(0)}
    )  # no searches
    capsys.readouterr()
    assert cli.main(["runs"], settings=s) == 0
    assert "failed" in capsys.readouterr().out


def test_no_command_shows_help(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([], settings=settings(tmp_path))
    assert exc.value.code == 2


def test_jobs_shows_posted_and_found_dates(tmp_path, capsys):
    from datetime import date

    from job_finder.db import open_db
    from job_finder.db.postings import upsert_cards

    s = settings(tmp_path)
    conn = open_db(s.db_path)
    upsert_cards(
        conn, [card(1)], seen_on=date(2026, 10, 20)
    )  # card(1) posted 2026-10-17
    conn.commit()
    conn.close()
    assert cli.main(["jobs"], settings=s) == 0
    out = capsys.readouterr().out
    assert "posted 2026-10-17" in out
    assert "found 2026-10-20" in out


def test_collect_crash_still_alerts(tmp_path, monkeypatch, capsys):
    calls: list[str] = []
    monkeypatch.setattr(
        cli, "send_discord", lambda url, text, *, client: calls.append(text) or True
    )

    def crash(*args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(cli, "run_collect", crash)
    s = settings(tmp_path, webhook="https://discord.example/hook")
    assert cli.main(["collect"], settings=s) == 1
    assert len(calls) == 1 and "database is locked" in calls[0]
    assert "database is locked" in capsys.readouterr().err


class FakeAdSource(FakeSource):
    """A source that can also fetch each ad's page."""

    def fetch_ad(self, url: str) -> AdDetail:
        return AdDetail("Feladatok\nMunka.", None, None, {})


def collected(tmp_path: Path, capsys, *args: str) -> Settings:
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    cli.main(["collect", *args], settings=s, sources={"profession": FakeAdSource(2)})
    capsys.readouterr()
    return s


def test_collect_runs_enrich_with_fake_sources(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    capsys.readouterr()
    code = cli.main(["collect"], settings=s, sources={"profession": FakeAdSource(2)})
    out = capsys.readouterr().out
    assert code == 0  # a missing key is a warning, not a failure
    assert "Ads read: 2, closed: 0, failed: 0; AI facts: off (no API key)" in out
    assert "[warning] ANTHROPIC_API_KEY is not set" in out


def test_collect_no_enrich(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    capsys.readouterr()
    cli.main(
        ["collect", "--no-enrich"], settings=s, sources={"profession": FakeAdSource(2)}
    )
    assert "Ads read" not in capsys.readouterr().out


def test_enrich_command_reads_pending_ads(tmp_path, capsys):
    s = collected(tmp_path, capsys, "--no-enrich")
    code = cli.main(["enrich"], settings=s, sources={"profession": FakeAdSource(0)})
    out = capsys.readouterr().out
    assert code == 0
    assert "Ads read: 2" in out
    cli.main(["runs", "--limit", "1"], settings=s)
    assert "ads 2, AI 0" in capsys.readouterr().out


def test_show_prints_card_ad_and_missing_facts(tmp_path, capsys):
    s = collected(tmp_path, capsys)
    assert cli.main(["show", "1"], settings=s) == 0
    out = capsys.readouterr().out
    assert "Job 0" in out
    assert "Feladatok\nMunka." in out
    assert "facts: none (card fields used)" in out


def test_show_unknown_id_is_usage_error(tmp_path, capsys):
    assert cli.main(["show", "99"], settings=settings(tmp_path)) == 2
    assert "no job with id 99" in capsys.readouterr().err


def test_usage_sums_tokens(tmp_path, capsys):
    from datetime import datetime

    from job_finder.db import open_db
    from job_finder.db.extractions import log_ai_call
    from job_finder.extract.ai import Usage

    s = settings(tmp_path)
    conn = open_db(s.db_path)
    for tokens in (Usage(1000, 500), Usage(2000, 500)):
        log_ai_call(
            conn,
            run_id=None,
            posting_id=None,
            purpose="extract",
            model="claude-haiku-5-5",
            prompt_version="extract-v1",
            outcome="ok",
            usage=tokens,
            at=datetime.now().astimezone(),
        )
    conn.commit()
    conn.close()
    assert cli.main(["usage"], settings=s) == 0
    out = capsys.readouterr().out
    # 3000 in × $0.10/M + 1000 out × $0.50/M = $0.0008
    assert "claude-haiku-5-5  calls 2  in 3,000  out 1,000  ≈ $0.0008 (estimate)" in out


def test_jobs_show_ids(tmp_path, capsys):
    s = collected(tmp_path, capsys)
    cli.main(["jobs"], settings=s)
    assert "#1 " in capsys.readouterr().out


def test_init_example_loads_preferences_once(tmp_path, capsys):
    from job_finder.db import open_db
    from job_finder.db.preferences import example_preferences, list_preferences
    from job_finder.db.searches import ensure_default_profile

    s = settings(tmp_path)
    assert cli.main(["init", "--example"], settings=s) == 0
    expected = len(example_preferences())
    assert f"Added {expected} example preferences." in capsys.readouterr().out
    assert cli.main(["init", "--example"], settings=s) == 0
    assert "Preferences already set; example not loaded." in capsys.readouterr().out
    conn = open_db(s.db_path)
    assert len(list_preferences(conn, ensure_default_profile(conn))) == expected
    conn.close()


def test_collect_reports_ads_skipped_by_card_rules(tmp_path, capsys):
    from job_finder.db import open_db
    from job_finder.db.preferences import replace_preferences
    from job_finder.db.searches import ensure_default_profile
    from job_finder.rank.prefs import Keywords, Preference

    s = settings(tmp_path)
    conn = open_db(s.db_path)
    hide_job_0 = Preference(
        label="no job 0",
        group="other",
        match=Keywords(terms=("0",), fields=("title",)),
        action="hide",
        weight=1,
        on_card=True,
    )
    replace_preferences(conn, ensure_default_profile(conn), [hide_job_0])
    conn.commit()
    conn.close()
    cli.main(["search", "add", "helpdesk"], settings=s)
    capsys.readouterr()
    cli.main(["collect"], settings=s, sources={"profession": FakeAdSource(2)})
    out = capsys.readouterr().out
    assert "Ads read: 1," in out
    assert "skipped by card rules: 1" in out
