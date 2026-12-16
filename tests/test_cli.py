import dataclasses
import sqlite3
from pathlib import Path

import pytest
from factories import card

from job_finder import cli
from job_finder.config import Settings
from job_finder.costs import CSV_HEADER
from job_finder.sources.base import AdDetail, SearchOutcome


def settings(
    tmp_path: Path, webhook: str | None = None, cost_webhook: str | None = None
) -> Settings:
    return Settings(
        db_path=tmp_path / "jobs.db",
        log_dir=tmp_path / "logs",
        request_interval=5.0,
        retry_wait=30.0,
        discord_webhook_url=webhook,
        discord_cost_webhook_url=cost_webhook,
        # Never the working directory's sources.toml (the Asus has a real one there).
        sources_path=tmp_path / "sources.toml",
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


def test_search_remove_stays_in_the_account(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    cli.main(["account", "add", "anna"], settings=s)
    capsys.readouterr()
    cli.main(["search", "list"], settings=s)
    search_id = capsys.readouterr().out.split("\n")[1].split()[0]
    assert (
        cli.main(["--account", "anna", "search", "remove", search_id], settings=s) == 2
    )
    assert "anna" in capsys.readouterr().err
    cli.main(["search", "list"], settings=s)
    assert "helpdesk" in capsys.readouterr().out  # the default account keeps it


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


def _spent_yesterday(s: Settings) -> None:
    from datetime import timedelta

    from job_finder.db import open_db
    from job_finder.db.extractions import log_ai_call
    from job_finder.extract.ai import Usage

    conn = open_db(s.db_path)
    log_ai_call(
        conn,
        run_id=None,
        posting_id=None,
        purpose="cv_tailor",
        model="claude-opus-5-5",
        prompt_version="v",
        outcome="ok",
        usage=Usage(250_000, 0),  # $1.00
        at=cli._now() - timedelta(days=1),
    )
    conn.commit()
    conn.close()


@pytest.mark.parametrize(
    ("cost_webhook", "expected"),
    [
        ("https://discord.example/cost", "https://discord.example/cost"),
        (None, "https://discord.example/hook"),
    ],
)
def test_cost_message_goes_to_cost_channel(
    tmp_path, monkeypatch, cost_webhook, expected
):
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        cli,
        "send_discord",
        lambda url, text, *, client: calls.append((url, text)) or True,
    )
    s = settings(
        tmp_path, webhook="https://discord.example/hook", cost_webhook=cost_webhook
    )
    cli.main(["search", "add", "helpdesk"], settings=s)
    _spent_yesterday(s)
    cli.main(["collect"], settings=s, sources={"profession": FakeSource(3)})
    assert len(calls) == 1
    url, text = calls[0]
    assert url == expected
    assert text.startswith("AI cost yesterday ≈ $1.00 (CVs $1.00)")


def test_cost_message_failure_keeps_exit_code(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "send_discord", lambda url, text, *, client: False)
    s = settings(tmp_path, cost_webhook="https://discord.example/cost")
    cli.main(["search", "add", "helpdesk"], settings=s)
    _spent_yesterday(s)
    assert cli.main(["collect"], settings=s, sources={"profession": FakeSource(3)}) == 0


def test_cost_message_error_keeps_exit_code(tmp_path, monkeypatch):
    import sqlite3

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(cli, "cost_message", broken)
    s = settings(tmp_path, cost_webhook="https://discord.example/cost")
    cli.main(["search", "add", "helpdesk"], settings=s)
    assert cli.main(["collect"], settings=s, sources={"profession": FakeSource(3)}) == 0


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
        conn, [card(1)], seen_on=date(2026, 10, 20), run_id=None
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
    assert (
        "extract  claude-haiku-5-5  calls 2  failed 0  in 3,000  out 1,000"
        "  cache w/r 0/0  ≈ $0.0008 (estimate)"
    ) in out
    assert cli.main(["usage", "--csv"], settings=s) == 0
    lines = capsys.readouterr().out.splitlines()
    today = datetime.now().astimezone().date().isoformat()
    assert lines == [
        ",".join(CSV_HEADER),
        f"{today},extract,claude-haiku-5-5,2,0,3000,1000,0,0,0.0008",
    ]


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
    from job_finder.db.preferences import replace_preferences, set_filter_state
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
    profile_id = ensure_default_profile(conn)
    replace_preferences(conn, profile_id, [hide_job_0])
    set_filter_state(conn, profile_id, "confirmed")  # only confirmed accounts count
    conn.commit()
    conn.close()
    cli.main(["search", "add", "helpdesk"], settings=s)
    capsys.readouterr()
    cli.main(["collect"], settings=s, sources={"profession": FakeAdSource(2)})
    out = capsys.readouterr().out
    assert "Ads read: 1," in out
    assert "skipped by card rules: 1" in out


PREFS_TOML = """
[[preference]]
label = "senior title"
group = "experience"
action = "hide"
on_card = true
keywords = ["senior"]
in = ["title"]

[[preference]]
label = "linux"
group = "skill"
action = "boost"
weight = 2
keywords = ["linux"]
in = ["title"]
"""


def ranked_db(tmp_path: Path) -> Settings:
    from dataclasses import replace
    from datetime import date

    from job_finder.db import open_db
    from job_finder.db.postings import upsert_cards

    s = settings(tmp_path)
    conn = open_db(s.db_path)
    titles = ["Rendszergazda", "Linux rendszergazda", "Senior Linux mérnök"]
    jobs = [replace(card(n), title=t) for n, t in enumerate(titles, start=1)]
    upsert_cards(conn, jobs, seen_on=date.today(), run_id=None)
    conn.commit()
    conn.close()
    (tmp_path / "prefs.toml").write_text(PREFS_TOML, "utf-8")
    return s


def test_ranked_orders_by_score_and_prints_reasons(tmp_path, capsys):
    s = ranked_db(tmp_path)
    assert cli.main(["prefs", "import", str(tmp_path / "prefs.toml")], settings=s) == 0
    capsys.readouterr()
    assert cli.main(["ranked"], settings=s) == 0
    out = capsys.readouterr().out
    assert out.index("Linux rendszergazda") < out.index("  #1  Rendszergazda")
    assert "+2 linux: linux" in out
    assert "[facts: card]" in out
    assert "Senior Linux" not in out
    assert "2 shown, 1 hidden (job-finder ranked --hidden)" in out


def test_ranked_skips_swiped_unless_all(tmp_path, capsys):
    from job_finder.db import open_db

    s = ranked_db(tmp_path)
    cli.main(["prefs", "import", str(tmp_path / "prefs.toml")], settings=s)
    conn = open_db(s.db_path)
    conn.execute(
        "INSERT INTO decisions (profile_id, posting_id, swipe, decided_at, score, hidden,"
        " facts_source, prefs_fingerprint) VALUES (1, 2, 'pass', '2026-10-19', 2, 0,"
        " 'card', 'x')"
    )
    conn.commit()
    conn.close()
    capsys.readouterr()
    assert cli.main(["ranked"], settings=s) == 0
    out = capsys.readouterr().out
    assert "Linux rendszergazda" not in out and "1 shown, 1 hidden" in out
    assert cli.main(["ranked", "--all"], settings=s) == 0
    assert "Linux rendszergazda" in capsys.readouterr().out


def test_ranked_hidden_lists_hide_reason(tmp_path, capsys):
    s = ranked_db(tmp_path)
    cli.main(["prefs", "import", str(tmp_path / "prefs.toml")], settings=s)
    capsys.readouterr()
    assert cli.main(["ranked", "--hidden"], settings=s) == 0
    out = capsys.readouterr().out
    assert "Senior Linux mérnök" in out
    assert "✕ senior title: senior" in out
    assert "#1  Rendszergazda" not in out  # visible jobs are not in the hidden pile


def test_ranked_without_prefs_hints_import(tmp_path, capsys):
    s = ranked_db(tmp_path)
    assert cli.main(["ranked"], settings=s) == 0
    out = capsys.readouterr().out
    assert "No preferences yet. Import some with: job-finder prefs import" in out
    assert "Senior Linux mérnök" in out  # unranked, nothing hidden


def test_prefs_import_list_disable(tmp_path, capsys):
    s = ranked_db(tmp_path)
    path = str(tmp_path / "prefs.toml")
    assert cli.main(["prefs", "import", path], settings=s) == 0
    assert "Imported 2 preferences (replaced 0)." in capsys.readouterr().out
    assert cli.main(["prefs", "import", path], settings=s) == 0
    assert "Imported 2 preferences (replaced 2)." in capsys.readouterr().out
    cli.main(["prefs", "list"], settings=s)
    listing = capsys.readouterr().out
    assert "senior title" in listing and "boost" in listing
    senior_id = next(
        line.split()[0] for line in listing.splitlines() if "senior title" in line
    )
    assert cli.main(["prefs", "disable", senior_id], settings=s) == 0
    capsys.readouterr()
    cli.main(["ranked"], settings=s)
    assert "Senior Linux mérnök" in capsys.readouterr().out
    assert cli.main(["prefs", "enable", "999"], settings=s) == 2


def test_prefs_import_bad_file_exit_2_db_unchanged(tmp_path, capsys):
    s = ranked_db(tmp_path)
    good = str(tmp_path / "prefs.toml")
    cli.main(["prefs", "import", good], settings=s)
    bad = tmp_path / "bad.toml"
    bad.write_text(PREFS_TOML.replace('action = "boost"', 'action = "bost"'), "utf-8")
    capsys.readouterr()
    assert cli.main(["prefs", "import", str(bad)], settings=s) == 2
    assert "preference 2 ('linux'): unknown action 'bost'" in capsys.readouterr().err
    assert (
        cli.main(["prefs", "import", str(tmp_path / "missing.toml")], settings=s) == 2
    )
    cli.main(["prefs", "list"], settings=s)
    assert "boost" in capsys.readouterr().out


def test_show_prints_ranking(tmp_path, capsys):
    s = ranked_db(tmp_path)
    cli.main(["prefs", "import", str(tmp_path / "prefs.toml")], settings=s)
    capsys.readouterr()
    assert cli.main(["show", "3"], settings=s) == 0
    out = capsys.readouterr().out
    assert "ranking: hidden, score +2" in out
    assert "  ✕ senior title: senior" in out


def test_ranked_uses_ad_address_for_area(tmp_path, capsys):
    # Bug #4: Budaörs is in Pest county; only the ad page's address says so.
    from dataclasses import replace
    from datetime import date, datetime

    from job_finder.db import open_db
    from job_finder.db.details import save_detail
    from job_finder.db.postings import upsert_cards

    s = settings(tmp_path)
    conn = open_db(s.db_path)
    jobs = [
        replace(card(1), title="Budaörsi helpdesk", location="Budaörs"),
        replace(card(2), title="Miskolci helpdesk", location="Miskolc"),
    ]
    upsert_cards(conn, jobs, seen_on=date.today(), run_id=None)
    for posting_id, town, county in (
        (1, "Budaörs", "Pest"),
        (2, "Miskolc", "Borsod-Abaúj-Zemplén"),
    ):
        address = {"addressLocality": town, "addressRegion": f"{county} megye"}
        save_detail(
            conn,
            posting_id,
            AdDetail("Feladatok", None, None, address),
            fetched_at=datetime.now().astimezone(),
        )
    conn.commit()
    conn.close()
    (tmp_path / "area.toml").write_text(
        '[[preference]]\nlabel = "outside Budapest and Pest"\ngroup = "location"\n'
        'action = "hide"\nnegate = true\narea_settlements = ["Budapest"]\n'
        'area_counties = ["Budapest", "Pest"]\n',
        "utf-8",
    )
    cli.main(["prefs", "import", str(tmp_path / "area.toml")], settings=s)
    capsys.readouterr()
    cli.main(["ranked"], settings=s)
    out = capsys.readouterr().out
    assert "Budaörsi helpdesk" in out
    assert "Miskolci helpdesk" not in out
    assert "1 shown, 1 hidden" in out


class CountingAdSource(FakeAdSource):
    def __init__(self, cards: int) -> None:
        super().__init__(cards)
        self.ad_calls = 0

    def fetch_ad(self, url: str) -> AdDetail:
        self.ad_calls += 1
        return super().fetch_ad(url)


def test_enrich_refetch_ads_reads_pages_again(tmp_path, capsys):
    s = collected(tmp_path, capsys)  # collect read both ads already
    source = CountingAdSource(0)
    cli.main(["enrich"], settings=s, sources={"profession": source})
    assert source.ad_calls == 0
    capsys.readouterr()
    assert (
        cli.main(
            ["enrich", "--refetch-ads"], settings=s, sources={"profession": source}
        )
        == 0
    )
    out = capsys.readouterr().out
    assert source.ad_calls == 2
    assert "Ad texts cleared for re-fetch: 2" in out
    assert "Ads read: 2" in out


def test_refetch_ads_keeps_texts_of_card_hidden_jobs(tmp_path, capsys):
    # Card-hidden ads are not fetched again, so clearing them would lose their text.
    from job_finder.db import open_db
    from job_finder.db.details import get_detail
    from job_finder.db.preferences import replace_preferences, set_filter_state
    from job_finder.db.searches import ensure_default_profile
    from job_finder.rank.prefs import Keywords, Preference

    s = collected(tmp_path, capsys)  # both ads read before any rule existed
    conn = open_db(s.db_path)
    hide_job_0 = Preference(
        label="no job 0",
        group="other",
        match=Keywords(terms=("0",), fields=("title",)),
        action="hide",
        weight=1,
        on_card=True,
    )
    profile_id = ensure_default_profile(conn)
    replace_preferences(conn, profile_id, [hide_job_0])
    set_filter_state(conn, profile_id, "confirmed")  # only confirmed accounts count
    conn.commit()
    hidden_id = conn.execute(
        "SELECT id FROM postings WHERE title = 'Job 0'"
    ).fetchone()[0]
    conn.close()
    source = CountingAdSource(0)
    cli.main(["enrich", "--refetch-ads"], settings=s, sources={"profession": source})
    assert "Ad texts cleared for re-fetch: 1" in capsys.readouterr().out
    assert source.ad_calls == 1
    conn = open_db(s.db_path)
    assert get_detail(conn, hidden_id) is not None
    conn.close()


def test_backup_command_prints_path(tmp_path, capsys):
    s = collected(tmp_path, capsys)
    out_dir = tmp_path / "backups"
    assert cli.main(["backup", "--dir", str(out_dir)], settings=s) == 0
    out = capsys.readouterr().out
    files = list(out_dir.glob("job-finder-*.db"))
    assert len(files) == 1
    assert f"Backup: {files[0]}" in out
    assert "removed 0 old" in out


def test_backup_uses_settings_dir_and_keep(tmp_path, capsys):
    from dataclasses import replace

    s = replace(settings(tmp_path), backup_dir=tmp_path / "b", backup_keep=1)
    cli.main(["init"], settings=s)
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "job-finder-2020-01-01.db").write_bytes(b"old")
    assert cli.main(["backup"], settings=s) == 0
    assert "removed 1 old" in capsys.readouterr().out
    assert [p.name for p in (tmp_path / "b").iterdir()] != ["job-finder-2020-01-01.db"]


def test_backup_does_not_migrate(v3_db_path, tmp_path, capsys):
    import sqlite3
    from dataclasses import replace

    s = replace(settings(tmp_path), db_path=v3_db_path)
    assert cli.main(["backup", "--dir", str(tmp_path / "b")], settings=s) == 0
    (copy,) = (tmp_path / "b").glob("job-finder-*.db")
    for path in (v3_db_path, copy):
        conn = sqlite3.connect(path)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        conn.close()


def test_backup_refuses_missing_database(tmp_path, capsys):
    s = settings(tmp_path)
    assert cli.main(["backup", "--dir", str(tmp_path / "b")], settings=s) == 2
    assert "no database at" in capsys.readouterr().err
    assert not s.db_path.exists()  # no empty stray database left behind


def test_backup_failure_exits_1_and_alerts(tmp_path, monkeypatch, capsys):
    from dataclasses import replace

    from job_finder import backup

    calls: list[str] = []
    monkeypatch.setattr(
        cli, "send_discord", lambda url, text, *, client: calls.append(text) or True
    )
    monkeypatch.setattr(
        backup, "_quick_check", lambda path: "database disk image is malformed"
    )
    s = replace(
        settings(tmp_path, webhook="https://discord.example/hook"),
        backup_dir=tmp_path / "b",
    )
    cli.main(["init"], settings=s)
    capsys.readouterr()
    assert cli.main(["backup"], settings=s) == 1
    assert "database disk image is malformed" in capsys.readouterr().err
    assert len(calls) == 1 and "backup failed" in calls[0]


def swiped_db(tmp_path: Path) -> Settings:
    """ranked_db with prefs imported and three swipes: a rescue, a pass and a like."""
    from datetime import datetime

    from job_finder.db import open_db
    from job_finder.db.decisions import add_decision, mark_applied
    from job_finder.db.preferences import list_preferences
    from job_finder.rank.fingerprint import prefs_fingerprint
    from job_finder.rank.ranker import Ranking, Reason

    s = ranked_db(tmp_path)
    cli.main(["prefs", "import", str(tmp_path / "prefs.toml")], settings=s)
    conn = open_db(s.db_path)
    today = prefs_fingerprint(list_preferences(conn, 1, enabled_only=True))
    at = datetime(2026, 10, 19, 9, 0)
    senior = Ranking(2, True, (Reason("hide", 0, "senior title: senior"),))
    linux = Ranking(2, False, (Reason("boost", 2, "linux: linux"),))
    add_decision(conn, 1, 3, "like", senior, "card", today, at=at)  # rescue
    add_decision(conn, 1, 2, "pass", linux, "card", "old000000000", at=at)  # high pass
    liked = add_decision(
        conn, 1, 1, "like", Ranking(0, False, ()), "card", today, at=at
    )
    mark_applied(conn, 1, liked, at=at, by="hand")
    conn.commit()
    conn.close()
    return s


def test_swipes_prints_counts(tmp_path, capsys):
    s = swiped_db(tmp_path)
    capsys.readouterr()
    assert cli.main(["swipes"], settings=s) == 0
    assert "2 liked (1 rescued), 1 passed, 1 applied" in capsys.readouterr().out


def test_no_decisions_message(tmp_path, capsys):
    s = ranked_db(tmp_path)
    for argv in (["swipes"], ["swipes", "--mismatches"]):
        assert cli.main(argv, settings=s) == 0
        assert "No swipes yet" in capsys.readouterr().out


def test_swipes_mismatches_report(tmp_path, capsys):
    s = swiped_db(tmp_path)
    capsys.readouterr()
    assert cli.main(["swipes", "--mismatches"], settings=s) == 0
    out = capsys.readouterr().out
    # Snapshot scores 2, 2, 0: quartiles 2 and 1.
    assert "Thresholds: high ≥ 2 (quartile), low ≤ 1 (quartile)" in out
    assert "Only 3 swipes so far: the thresholds are rough." in out
    assert out.index("Rescues") < out.index("#3  Senior Linux mérnök")
    assert "#2  Linux rendszergazda" in out
    assert "+2 → +2 *  [card]  #2" in out  # passed under older preferences
    assert "#1  Rendszergazda" in out  # liked with score 0 <= low


def test_swipes_mismatches_thresholds_given(tmp_path, capsys):
    s = swiped_db(tmp_path)
    capsys.readouterr()
    argv = ["swipes", "--mismatches", "--high", "5", "--low", "-1"]
    assert cli.main(argv, settings=s) == 0
    out = capsys.readouterr().out
    assert "Thresholds: high ≥ 5 (given), low ≤ -1 (given)" in out
    assert "#2  Linux" not in out and "#1  Rendszergazda" not in out
    assert "#3  Senior Linux mérnök" in out  # a rescue needs no threshold


def test_swipes_clear_refuses_while_one_is_applied(tmp_path, capsys, monkeypatch):
    s = swiped_db(tmp_path)
    capsys.readouterr()
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("asked"))
    assert cli.main(["swipes", "--clear"], settings=s) == 2
    assert "--include-applied" in capsys.readouterr().err
    cli.main(["swipes"], settings=s)
    assert "2 liked (1 rescued), 1 passed, 1 applied" in capsys.readouterr().out


def test_swipes_clear_asks_and_no_keeps_them(tmp_path, capsys, monkeypatch):
    s = swiped_db(tmp_path)
    capsys.readouterr()
    prompts: list[str] = []
    monkeypatch.setattr("builtins.input", lambda p: prompts.append(p) or "n")
    assert cli.main(["swipes", "--clear", "--include-applied"], settings=s) == 0
    assert "Nothing cleared." in capsys.readouterr().out
    assert prompts == ["Clear 2 liked (1 applied) and 1 passed? [y/N] "]
    cli.main(["swipes"], settings=s)
    assert "2 liked" in capsys.readouterr().out


def test_swipes_clear_yes_returns_jobs_to_the_feed(tmp_path, capsys, monkeypatch):
    s = swiped_db(tmp_path)
    capsys.readouterr()
    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert cli.main(["swipes", "--clear", "--include-applied"], settings=s) == 0
    assert "Cleared 3 swipes." in capsys.readouterr().out
    cli.main(["swipes"], settings=s)
    assert "No swipes yet" in capsys.readouterr().out
    assert cli.main(["ranked"], settings=s) == 0
    assert "Linux rendszergazda" in capsys.readouterr().out


def test_swipes_clear_without_swipes(tmp_path, capsys):
    s = ranked_db(tmp_path)
    assert cli.main(["swipes", "--clear"], settings=s) == 0
    assert "No swipes yet" in capsys.readouterr().out


FAMILIES_TOML = """
[[preference]]
label = "my job type"
group = "job_type"
action = "boost"
weight = 3
role_families = ["network", "data"]
"""


def test_retry_failed_uses_the_family_prompt_version(tmp_path, capsys):
    from job_finder.db import open_db
    from job_finder.extract.ai import prompt_version_for

    s = collected(tmp_path, capsys, "--no-enrich")
    (tmp_path / "families.toml").write_text(FAMILIES_TOML, "utf-8")
    cli.main(["prefs", "import", str(tmp_path / "families.toml")], settings=s)
    conn = open_db(s.db_path)
    conn.execute(
        "INSERT INTO extractions (posting_id, model, prompt_version, status, error,"
        " created_at) VALUES (1, 'm', ?, 'failed', 'x', '2026-10-22')",
        (prompt_version_for(("network", "data")),),
    )
    conn.commit()
    conn.close()
    capsys.readouterr()
    argv = ["enrich", "--retry-failed"]
    cli.main(argv, settings=s, sources={"profession": FakeAdSource(0)})
    assert "Failed AI extractions cleared for retry: 1" in capsys.readouterr().out


# Phase 9a: accounts.


def test_account_add_list_login(tmp_path, capsys):
    s = settings(tmp_path)
    assert (
        cli.main(["account", "add", "anna", "--login", "Anna@Example.com"], settings=s)
        == 0
    )
    assert cli.main(["account", "login", "default", "me@example.com"], settings=s) == 0
    capsys.readouterr()
    assert cli.main(["account", "list"], settings=s) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any("anna" in line and "anna@example.com" in line for line in lines)
    assert any("default" in line and "me@example.com" in line for line in lines)


def test_account_list_shows_a_dash_without_login(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["account", "add", "anna"], settings=s)
    capsys.readouterr()
    cli.main(["account", "list"], settings=s)
    assert any(
        "anna" in line and "—" in line for line in capsys.readouterr().out.splitlines()
    )


def test_account_add_language_hungarian_by_default(tmp_path, capsys):
    s = settings(tmp_path)
    assert cli.main(["account", "add", "bob"], settings=s) == 0
    assert cli.main(["account", "add", "cy", "--language", "en"], settings=s) == 0
    capsys.readouterr()
    cli.main(["account", "list"], settings=s)
    lines = capsys.readouterr().out.splitlines()
    assert "language" in lines[0]
    assert any(line.split()[1:2] == ["bob"] and " hu " in line for line in lines)
    assert any(line.split()[1:2] == ["cy"] and " en " in line for line in lines)
    assert any(line.split()[1:2] == ["default"] and " en " in line for line in lines)


def test_account_add_turns_cv_after_like_off(tmp_path):
    from job_finder.db import open_db

    s = settings(tmp_path)
    assert cli.main(["account", "add", "bob"], settings=s) == 0
    conn = open_db(s.db_path)
    rows = dict(conn.execute("SELECT name, cv_after_like FROM profiles").fetchall())
    conn.close()
    assert rows == {"default": 1, "bob": 0}


def test_account_login_taken_is_a_usage_error(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["account", "add", "anna", "--login", "anna@example.com"], settings=s)
    assert (
        cli.main(["account", "login", "default", "ANNA@example.com"], settings=s) == 2
    )
    assert "anna" in capsys.readouterr().err


def test_account_add_taken_name_is_a_usage_error(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["account", "add", "anna"], settings=s)
    assert cli.main(["account", "add", "anna"], settings=s) == 2
    assert "anna" in capsys.readouterr().err


def test_prefs_import_into_other_account(tmp_path, capsys):
    s = ranked_db(tmp_path)
    cli.main(["account", "add", "anna"], settings=s)
    path = str(tmp_path / "prefs.toml")
    assert cli.main(["--account", "anna", "prefs", "import", path], settings=s) == 0
    capsys.readouterr()
    cli.main(["--account", "anna", "prefs", "list"], settings=s)
    assert "linux" in capsys.readouterr().out
    cli.main(["prefs", "list"], settings=s)
    assert "linux" not in capsys.readouterr().out


def test_ranked_uses_the_accounts_preferences(tmp_path, capsys):
    s = ranked_db(tmp_path)
    cli.main(["account", "add", "anna"], settings=s)
    cli.main(
        ["--account", "anna", "prefs", "import", str(tmp_path / "prefs.toml")],
        settings=s,
    )
    capsys.readouterr()
    cli.main(["--account", "anna", "ranked"], settings=s)
    assert "+2 linux: linux" in capsys.readouterr().out
    cli.main(["ranked"], settings=s)
    assert "No preferences yet" in capsys.readouterr().out


def test_search_add_into_other_account_and_list(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["account", "add", "anna"], settings=s)
    assert cli.main(["--account", "anna", "search", "add", "orvos"], settings=s) == 0
    assert cli.main(["search", "add", "helpdesk"], settings=s) == 0
    capsys.readouterr()
    cli.main(["search", "list"], settings=s)
    lines = capsys.readouterr().out.splitlines()
    assert any("orvos" in line and "anna" in line for line in lines)
    assert any("helpdesk" in line and "default" in line for line in lines)


def test_unknown_account_is_a_usage_error(tmp_path, capsys):
    assert cli.main(["--account", "nobody", "ranked"], settings=settings(tmp_path)) == 2
    err = capsys.readouterr().err
    assert "nobody" in err and "job-finder account add nobody" in err


def test_prefs_enable_other_accounts_id_refused(tmp_path, capsys):
    s = ranked_db(tmp_path)
    cli.main(["prefs", "import", str(tmp_path / "prefs.toml")], settings=s)
    cli.main(["account", "add", "anna"], settings=s)
    capsys.readouterr()
    cli.main(["prefs", "list"], settings=s)
    pref_id = capsys.readouterr().out.splitlines()[1].split()[0]
    assert cli.main(["--account", "anna", "prefs", "disable", pref_id], settings=s) == 2
    assert "anna" in capsys.readouterr().err
    assert cli.main(["prefs", "disable", pref_id], settings=s) == 0


def test_enrich_extractor_reads_unconfirmed_accounts_families(tmp_path, monkeypatch):
    # The AI reads every account's job types (and the prompt version follows them),
    # while the card check leaves an account out until it is confirmed.
    from dataclasses import replace

    from job_finder.db import open_db
    from job_finder.db.preferences import (
        enabled_preference_sets,
        replace_preferences,
    )
    from job_finder.db.searches import ensure_default_profile
    from job_finder.rank.prefs import Preference, RoleFamilies, union_role_families

    s = replace(settings(tmp_path), anthropic_api_key="test-key")
    conn = open_db(s.db_path)
    rule = Preference(
        label="job types",
        group="other",
        match=RoleFamilies(("network",)),
        action="boost",
        weight=1,
    )
    replace_preferences(conn, ensure_default_profile(conn), [rule])  # state: empty
    seen: dict = {}

    class FakeExtractor:
        def __init__(self, client, *, model, families, english):
            seen["families"] = families
            seen["english"] = english

    captured: dict = {}

    def fake_run_enrich(*args, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(cli, "ClaudeExtractor", FakeExtractor)
    monkeypatch.setattr(cli, "run_enrich", fake_run_enrich)
    cli._run_enrich(conn, 1, s, {})

    assert seen["families"] == ("network",)
    assert seen["families"] == union_role_families(enabled_preference_sets(conn))
    assert captured["pref_sets"] == []  # the card check skips the unconfirmed account
    # The API writes the English words, or the subscription does: never both, never none.
    assert (seen["english"], captured["translate"]) == (True, None)
    cli._run_enrich(conn, 1, dataclasses.replace(s, translate="subscription"), {})
    assert seen["english"] is False and captured["translate"] is not None
    conn.close()


FORMABLE_TOML = """
[[preference]]
label = "my junior"
group = "experience"
action = "boost"
weight = 4
keywords = ["junior"]
in = ["title"]

[[preference]]
label = "hide manager"
group = "job_type"
action = "hide"
keywords = ["manager"]
in = ["title", "categories"]

[[preference]]
label = "linux"
group = "skill"
action = "boost"
weight = 2
keywords = ["linux"]
in = ["title"]
"""


def converted_db(tmp_path: Path, capsys) -> Settings:
    s = settings(tmp_path)
    (tmp_path / "formable.toml").write_text(FORMABLE_TOML, "utf-8")
    assert (
        cli.main(["prefs", "import", str(tmp_path / "formable.toml")], settings=s) == 0
    )
    capsys.readouterr()
    return s


def account_state(s: Settings):
    from job_finder.db import open_db
    from job_finder.db.preferences import get_form

    conn = open_db(s.db_path)
    try:
        return get_form(conn, 1)
    finally:
        conn.close()


def test_prefs_import_without_a_form_marks_confirmed(tmp_path, capsys):
    s = converted_db(tmp_path, capsys)
    form, state = account_state(s)
    assert form is None and state == "confirmed"


def test_filters_convert_dry_run_prints_and_writes_nothing(tmp_path, capsys):
    s = converted_db(tmp_path, capsys)
    assert cli.main(["filters", "convert"], settings=s) == 0
    out = capsys.readouterr().out
    assert "junior" in out and "manager" in out
    assert "linux: the form has no place for it" in out
    assert "my junior: 4 -> 6" in out
    assert "dry run" in out.lower()
    assert "come back live from the approved CV" in out
    form, state = account_state(s)
    assert form is None and state == "confirmed"


def test_filters_convert_write_saves_confirmed_then_refuses(tmp_path, capsys):
    s = converted_db(tmp_path, capsys)
    assert cli.main(["filters", "convert", "--write"], settings=s) == 0
    capsys.readouterr()
    form, state = account_state(s)
    assert form is not None and form.level == "junior" and state == "confirmed"
    assert form.hide_titles == ("manager",)
    assert cli.main(["filters", "convert", "--write"], settings=s) == 2
    assert "set in the app" in capsys.readouterr().err
    assert cli.main(["filters", "convert"], settings=s) == 2
    assert "set in the app" in capsys.readouterr().err


def test_prefs_commands_refused_for_an_account_with_a_form(tmp_path, capsys):
    s = converted_db(tmp_path, capsys)
    cli.main(["filters", "convert", "--write"], settings=s)
    capsys.readouterr()
    for argv in (
        ["prefs", "import", str(tmp_path / "formable.toml")],
        ["prefs", "enable", "1"],
        ["prefs", "disable", "1"],
    ):
        assert cli.main(argv, settings=s) == 2
        assert "set in the app" in capsys.readouterr().err
    assert cli.main(["prefs", "list"], settings=s) == 0


def test_filters_convert_write_with_no_enabled_rules_is_refused(tmp_path, capsys):
    s = settings(tmp_path)
    assert cli.main(["filters", "convert", "--write"], settings=s) == 2
    assert "nothing to convert" in capsys.readouterr().err
    assert account_state(s) == (None, "empty")


# The daily AI limit per account (docs/plan-daily-limit.md).


def _limit_of(s, name: str):
    conn = sqlite3.connect(s.db_path)
    row = conn.execute("SELECT daily_limit_usd FROM profiles WHERE name = ?", (name,))
    value = row.fetchone()[0]
    conn.close()
    return value


def test_account_limit_set_and_default(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["account", "add", "Teszt"], settings=s)
    capsys.readouterr()

    assert cli.main(["account", "limit", "Teszt", "2"], settings=s) == 0
    assert capsys.readouterr().out.strip() == "Teszt: $2.00 a day."
    assert _limit_of(s, "Teszt") == 2.0

    assert cli.main(["account", "limit", "Teszt", "--default"], settings=s) == 0
    assert capsys.readouterr().out.strip() == "Teszt: the default, $0.50 a day."
    assert _limit_of(s, "Teszt") is None


@pytest.mark.parametrize(
    "args",
    [
        ["Teszt", "-1"],
        ["Teszt", "abc"],
        ["Teszt", "nan"],
        ["Nincs", "1"],
        ["Teszt", "1", "--default"],
        ["Teszt"],
    ],
)
def test_account_limit_bad_values(tmp_path, capsys, args):
    s = settings(tmp_path)
    cli.main(["account", "add", "Teszt"], settings=s)
    cli.main(["account", "limit", "Teszt", "3"], settings=s)
    capsys.readouterr()

    assert cli.main(["account", "limit", *args], settings=s) == 2
    assert _limit_of(s, "Teszt") == 3.0


def test_account_list_shows_limit_and_today(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["account", "add", "Teszt"], settings=s)
    cli.main(["account", "add", "Anna"], settings=s)
    cli.main(["account", "limit", "Anna", "1.5"], settings=s)
    capsys.readouterr()

    assert cli.main(["account", "list"], settings=s) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["id", "name", "login", "language", "limit", "today"]
    teszt = next(line for line in lines if "Teszt" in line).split()
    anna = next(line for line in lines if "Anna" in line).split()
    assert teszt[-2:] == ["$0.50*", "$0.00"]
    assert anna[-2:] == ["$1.50", "$0.00"]


def test_enrich_reads_in_a_batch_unless_live(tmp_path, capsys, monkeypatch):
    seen: list[bool] = []
    real = cli.run_enrich

    def spy(*args, **kwargs):
        seen.append(kwargs["batch"])
        return real(*args, **kwargs)

    monkeypatch.setattr(cli, "run_enrich", spy)
    s = collected(tmp_path, capsys)
    sources = {"profession": FakeAdSource(0)}
    cli.main(["enrich"], settings=s, sources=sources)
    cli.main(["enrich", "--live"], settings=s, sources=sources)
    assert seen == [True, True, False]  # collect, enrich, enrich --live


class PacedSource(FakeSource):
    """A searched source with a fetcher: records the spacing in force at each search."""

    def __init__(self, cards: int) -> None:
        super().__init__(cards)

        class _Fetcher:
            slowed: float | None = None

            def slow_down(self, host: str, seconds: float | None) -> None:
                if host == "www.profession.hu":
                    self.slowed = seconds

        self._fetcher = _Fetcher()
        self.paces: list[float | None] = []

    def search(self, keyword: str, max_pages: int) -> SearchOutcome:
        self.paces.append(self._fetcher.slowed)
        return super().search(keyword, max_pages)


def test_collect_spreads_the_night_and_reads_at_the_floor(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    one_am = datetime(2026, 11, 19, 1, 0, tzinfo=timezone(timedelta(hours=1)))
    monkeypatch.setattr(cli, "_now", lambda: one_am)
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)  # 2 pages: 2 requests
    source = PacedSource(1)
    cli.main(
        ["collect", "--no-enrich", "--night"],
        settings=s,
        sources={"profession": source},
    )
    assert source.paces == [16200 / 2]
    assert source._fetcher.slowed is None  # back to the floor for the ad pages


def test_a_night_that_does_not_fit_warns(tmp_path, monkeypatch, capsys):
    # 05:29: two pages at the 5 s floor still fit; at 05:30 they end late, a warning
    # (it reaches Discord and `job-finder runs`).
    from datetime import datetime, timedelta, timezone

    late = datetime(2026, 11, 19, 5, 30, tzinfo=timezone(timedelta(hours=1)))
    monkeypatch.setattr(cli, "_now", lambda: late)
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    capsys.readouterr()
    cli.main(
        ["collect", "--no-enrich", "--night"],
        settings=s,
        sources={"profession": PacedSource(1)},
    )
    out = capsys.readouterr().out
    assert "[warning] The night's 2 search pages end after 05:30" in out


def test_collect_by_hand_never_waits(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    one_am = datetime(2026, 11, 19, 1, 0, tzinfo=timezone(timedelta(hours=1)))
    monkeypatch.setattr(cli, "_now", lambda: one_am)
    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    source = PacedSource(1)
    cli.main(["collect", "--no-enrich"], settings=s, sources={"profession": source})
    assert source.paces == [s.request_interval]


# ---- jobs migrate / jobs unlisted (the one job list)


def _migrate_db(tmp_path: Path, capsys) -> Settings:
    from job_finder.db import open_db
    from job_finder.db.accounts import account_by_name
    from job_finder.db.preferences import save_form
    from job_finder.rank.form import FilterForm

    s = settings(tmp_path)
    cli.main(["account", "add", "anna"], settings=s)
    cli.main(["search", "add", "rendszergazda"], settings=s)
    cli.main(["search", "add", "furcsa kulcsszo"], settings=s)
    cli.main(["--account", "anna", "search", "add", "könyvelő"], settings=s)
    conn = open_db(s.db_path)
    anna = account_by_name(conn, "anna")
    assert anna is not None
    form = FilterForm(job_types=("helpdesk", "valami más"), remote_ok=True)
    save_form(conn, anna.id, form, "confirmed")
    conn.commit()
    conn.close()
    capsys.readouterr()
    return s


def _state(s: Settings, name: str):
    from job_finder.db import open_db
    from job_finder.db.accounts import account_by_name
    from job_finder.db.jobs import picked_jobs
    from job_finder.db.preferences import get_form
    from job_finder.db.searches import list_searches

    conn = open_db(s.db_path)
    account = account_by_name(conn, name)
    assert account is not None
    form, _ = get_form(conn, account.id)
    state = (
        picked_jobs(conn, account.id),
        [x.keyword for x in list_searches(conn, account.id)],
        form.job_types if form else None,
    )
    conn.close()
    return state


def test_jobs_migrate_dry_run_prints_and_changes_nothing(tmp_path, capsys):
    s = _migrate_db(tmp_path, capsys)
    assert cli.main(["jobs", "migrate"], settings=s) == 0
    out = capsys.readouterr().out
    assert "rendszergazda → system administrator" in out
    assert "removed: furcsa kulcsszo" in out
    assert "könyvelő → accountant" in out
    assert "helpdesk → helpdesk" in out
    assert "valami más" in out
    assert "--apply" in out
    assert _state(s, "anna") == ([], ["könyvelő"], ("helpdesk", "valami más"))


def test_jobs_migrate_apply_moves_everything(tmp_path, capsys):
    s = _migrate_db(tmp_path, capsys)
    assert cli.main(["jobs", "migrate", "--apply"], settings=s) == 0
    capsys.readouterr()
    assert _state(s, "default") == (["system-administrator"], [], None)
    picked, searches, job_types = _state(s, "anna")
    assert picked == ["accountant", "helpdesk"]
    assert searches == []
    assert job_types == ()
    # A second run finds nothing left to move.
    assert cli.main(["jobs", "migrate", "--apply"], settings=s) == 0
    assert _state(s, "anna")[0] == ["accountant", "helpdesk"]


def test_jobs_migrate_leaves_a_disabled_search_alone(tmp_path, capsys):
    # A search switched off by hand is not a job the account wants: not moved, kept.
    from job_finder.db import open_db

    s = _migrate_db(tmp_path, capsys)
    conn = open_db(s.db_path)
    conn.execute(
        "UPDATE saved_searches SET enabled = 0 WHERE keyword = 'rendszergazda'"
    )
    conn.commit()
    conn.close()
    assert cli.main(["jobs", "migrate"], settings=s) == 0
    assert "rendszergazda" not in capsys.readouterr().out
    assert cli.main(["jobs", "migrate", "--apply"], settings=s) == 0
    assert _state(s, "default")[:2] == ([], ["rendszergazda"])


def test_jobs_migrate_warns_about_a_job_type_rule(tmp_path, capsys):
    # An imported role_families rule keeps its +3/-8 next to the picked jobs' own.
    s = _migrate_db(tmp_path, capsys)
    prefs = tmp_path / "families.toml"
    prefs.write_text(FAMILIES_TOML, encoding="utf-8")
    cli.main(["prefs", "import", str(prefs)], settings=s)
    capsys.readouterr()
    assert cli.main(["jobs", "migrate"], settings=s) == 0
    out = capsys.readouterr().out
    assert 'default: still has the job type rule "my job type"' in out


def test_jobs_with_only_limit_still_lists_recent_jobs(tmp_path, capsys):
    s = collected(tmp_path, capsys)
    assert cli.main(["jobs", "--limit", "5"], settings=s) == 0
    assert "Job 0" in capsys.readouterr().out


def test_jobs_unlisted_counts_job_types_the_list_misses(tmp_path, capsys):
    from datetime import datetime, timedelta

    from factories import ai_facts

    from job_finder.db import open_db
    from job_finder.db.extractions import save_extraction

    s = settings(tmp_path)
    cli.main(["search", "add", "helpdesk"], settings=s)
    cli.main(
        ["collect", "--no-enrich"], settings=s, sources={"profession": FakeAdSource(5)}
    )
    capsys.readouterr()
    now = datetime.now().astimezone()
    conn = open_db(s.db_path)
    ids = [r[0] for r in conn.execute("SELECT id FROM postings ORDER BY id")]
    types = [
        "drónpilóta",
        "drónpilóta",
        "rendszergazda",
        "kutyakozmetikus",
        "drónpilóta",
    ]
    for posting_id, job_type in zip(ids, types, strict=True):
        save_extraction(
            conn,
            posting_id,
            model="m",
            prompt_version="extract-v7",
            facts=ai_facts(job_type=job_type),
            error=None,
            created_at=now - timedelta(days=40 if job_type == "kutyakozmetikus" else 1),
        )
    conn.commit()
    conn.close()

    assert cli.main(["jobs", "unlisted", "--days", "30"], settings=s) == 0
    out = capsys.readouterr().out
    assert "3  drónpilóta" in out
    assert "rendszergazda" not in out  # on the list
    assert "kutyakozmetikus" not in out  # older than 30 days


def test_restore_drill_opens_the_newest_backup(tmp_path, capsys):
    s = collected(tmp_path, capsys)
    backups = tmp_path / "backups"
    assert cli.main(["backup", "--dir", str(backups)], settings=s) == 0
    capsys.readouterr()
    assert cli.main(["restore-drill", "--dir", str(backups)], settings=s) == 0
    out = capsys.readouterr().out
    assert "Restore drill: OK" in out
    assert "postings: 2 (live: 2)" in out


def test_restore_drill_without_a_backup_fails(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["init"], settings=s)
    capsys.readouterr()
    assert cli.main(["restore-drill", "--dir", str(tmp_path / "none")], settings=s) == 1
    assert "no backup" in capsys.readouterr().err


def test_restore_drill_works_with_the_live_db_moved_aside(tmp_path, capsys):
    # docs/restore.md: the broken DB is moved aside before a backup is picked; the
    # drill must still run, and never tell the person to `init` an empty one.
    s = collected(tmp_path, capsys)
    backups = tmp_path / "backups"
    cli.main(["backup", "--dir", str(backups)], settings=s)
    s.db_path.rename(s.db_path.with_name("broken.db"))
    capsys.readouterr()
    [backup] = backups.iterdir()
    assert cli.main(["restore-drill", "--backup", str(backup)], settings=s) == 0
    captured = capsys.readouterr()
    assert "Restore drill: OK" in captured.out
    assert "postings: 2 (live: none)" in captured.out
    assert "init" not in captured.err
    assert not s.db_path.exists()  # the drill made no live database


def test_show_ranks_with_the_keywords_that_found_the_ad(tmp_path, capsys):
    # The feed pushes an ad found by one of my jobs' keywords down less (-4, not -8);
    # show must rank it the same way.
    from dataclasses import replace
    from datetime import date

    from job_finder.db import open_db
    from job_finder.db.jobs import add_job, record_keywords
    from job_finder.db.postings import upsert_cards
    from job_finder.db.searches import ensure_default_profile

    s = settings(tmp_path)
    conn = open_db(s.db_path)
    upsert_cards(
        conn, [replace(card(1), title="Kolléga")], seen_on=date.today(), run_id=None
    )
    record_keywords(conn, "profession", "Sysadmin", ["1"])
    add_job(conn, ensure_default_profile(conn), "system-administrator")
    conn.commit()
    conn.close()

    assert cli.main(["show", "1"], settings=s) == 0
    assert "ranking: score -4" in capsys.readouterr().out


def test_account_list_limit_column(tmp_path, capsys):
    s = settings(tmp_path)
    cli.main(["account", "add", "anna"], settings=s)
    cli.main(["account", "add", "bob"], settings=s)
    cli.main(["account", "limit", "anna", "2"], settings=s)
    capsys.readouterr()
    cli.main(["account", "list"], settings=s)
    lines = capsys.readouterr().out.splitlines()
    assert any(line.split()[1:2] == ["anna"] and "$2.00 " in line for line in lines)
    assert any(line.split()[1:2] == ["bob"] and "$0.50*" in line for line in lines)


def test_bad_settings_print_one_line_and_exit_2(monkeypatch, capsys):
    monkeypatch.setenv("JOB_FINDER_AI_DAILY_LIMIT_USD", "-1")
    assert cli.main(["runs"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("job-finder: JOB_FINDER_AI_DAILY_LIMIT_USD")
    assert "Traceback" not in err
