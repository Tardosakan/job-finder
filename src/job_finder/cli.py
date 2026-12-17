"""The `job-finder` command."""

import argparse
import csv
import json
import logging
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path

import anthropic
import httpx

from job_finder.backup import (
    BackupError,
    backup_database,
    newest_backup,
    restore_drill,
)
from job_finder.config import Settings, load_settings
from job_finder.costs import CSV_HEADER, cost_message, row_usd
from job_finder.cv.ai import ask_subscription
from job_finder.db import open_db
from job_finder.db.accounts import (
    account_by_name,
    add_account,
    list_accounts,
    set_daily_limit,
    set_login,
)
from job_finder.db.connection import connect, schema_version
from job_finder.db.decisions import all_decisions, clear_decisions, swipe_counts
from job_finder.db.details import forget_ad_texts, get_detail, refetchable_postings
from job_finder.db.extractions import (
    delete_failed,
    latest_extraction,
    latest_facts,
    usage_rows,
)
from job_finder.db.jobs import posting_keywords
from job_finder.db.migrate import LATEST_VERSION
from job_finder.db.postings import get_posting, recent_postings
from job_finder.db.preferences import (
    account_preferences,
    card_check_sets,
    enabled_preference_sets,
    example_preferences,
    get_form,
    list_preferences,
    replace_preferences,
    save_form,
    set_enabled,
    set_filter_state,
)
from job_finder.db.requests import account_spend_usd, checkpoint_wal
from job_finder.db.runs import recent_runs, start_run
from job_finder.db.searches import (
    DEFAULT_PROFILE,
    EXAMPLE_KEYWORDS,
    add_search,
    ensure_default_profile,
    job_sites,
    list_searches,
    planned_searches,
    profile_names,
    remove_search,
)
from job_finder.enrich import EnrichReport, run_enrich
from job_finder.extract.ai import ClaudeExtractor, prompt_version_for
from job_finder.health import Problem
from job_finder.http import PoliteFetcher, make_client
from job_finder.job_moves import apply_move, plan_moves, unlisted_job_types
from job_finder.jobs import JOBS_TOML, load_jobs
from job_finder.language import LANGUAGES
from job_finder.logging_setup import configure_logging
from job_finder.notify import format_alert, send_discord
from job_finder.pacing import night_interval, night_late_s, pace
from job_finder.pipeline import run_collect
from job_finder.rank.feed import current_rankings, families_read, ranked_jobs
from job_finder.rank.fingerprint import prefs_fingerprint
from job_finder.rank.form import form_from_preferences, form_preferences
from job_finder.rank.prefs import (
    PreferenceError,
    load_preferences_file,
    union_role_families,
)
from job_finder.rank.ranker import hidden_for_everyone, job_view, rank
from job_finder.rank.report import (
    default_thresholds,
    format_report,
    mismatches,
    snapshot_from_row,
)
from job_finder.sources.base import Collector, DetailSource, Source, Terms
from job_finder.sources.places import DEFAULT_RULE, PlaceRule
from job_finder.sources.registry import (
    SourceConfigError,
    available,
    load_config,
)

log = logging.getLogger(__name__)


class UsageError(Exception):
    """Bad input from the user: printed to stderr, exit code 2."""


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    sources: Mapping[str, Collector | Source] | None = None,
) -> int:
    args = _parser().parse_args(argv)
    if settings is None:
        try:
            settings = load_settings()
        except ValueError as error:  # a bad .env value: one line, not a traceback
            print(f"job-finder: {error}", file=sys.stderr)
            return 2
    # Only deliberate commands change the schema: never the web app behind the timers'
    # back, and a backup "before the migration" must really be the old schema.
    if getattr(args, "migrate", True):
        conn = open_db(settings.db_path)
    elif not settings.db_path.exists() and getattr(args, "live_db_optional", False):
        # The restore drill: mid-disaster the live DB may be moved aside on purpose.
        return args.handler(args, None, settings, sources)
    elif not settings.db_path.exists():
        print(
            f"job-finder: no database at {settings.db_path}: run `job-finder init`",
            file=sys.stderr,
        )
        return 2
    else:
        conn = connect(settings.db_path)
    try:
        return args.handler(args, conn, settings, sources)
    except UsageError as exc:
        print(f"job-finder: {exc}", file=sys.stderr)
        return 2
    finally:
        conn.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="job-finder", description="Collect job ads you search for."
    )
    parser.add_argument(
        "--account",
        default=DEFAULT_PROFILE,
        help="whose searches, preferences and swipes (default: %(default)s)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    account = commands.add_parser("account", help="manage accounts (one per person)")
    account_commands = account.add_subparsers(dest="account_command", required=True)
    account_commands.add_parser("list", help="list accounts").set_defaults(
        handler=_account_list
    )
    account_add = account_commands.add_parser(
        "add",
        help="add an account",
        description="Add an account. It starts with 'Make a CV automatically for saved jobs' off;"
        " the person can switch it on in the app's Settings.",
    )
    account_add.add_argument("name")
    account_add.add_argument("--login", help="the Tailscale login that opens it")
    account_add.add_argument(
        "--language",
        choices=LANGUAGES,
        default="hu",
        help="the language the app speaks to it (default: hu)",
    )
    account_add.set_defaults(handler=_account_add)
    account_login = account_commands.add_parser(
        "login", help="set the Tailscale login that opens an account"
    )
    account_login.add_argument("name")
    account_login.add_argument("login")
    account_login.set_defaults(handler=_account_login)
    account_limit = account_commands.add_parser(
        "limit", help="set an account's daily AI limit in US dollars"
    )
    account_limit.add_argument("name")
    account_limit.add_argument("usd", nargs="?", help="dollars a day, e.g. 0.5")
    account_limit.add_argument(
        "--default", action="store_true", help="back to the settings default"
    )
    account_limit.set_defaults(handler=_account_limit)

    init = commands.add_parser("init", help="create the database")
    init.add_argument(
        "--example",
        action="store_true",
        help="add the example IT searches and preferences",
    )
    init.set_defaults(handler=_init)

    search = commands.add_parser("search", help="manage saved searches")
    search_commands = search.add_subparsers(dest="search_command", required=True)
    add = search_commands.add_parser("add", help="add a saved search")
    add.add_argument("keyword")
    add.add_argument("--pages", type=int, default=2, help="result pages to read (1-5)")
    add.set_defaults(handler=_search_add)
    search_commands.add_parser("list", help="list saved searches").set_defaults(
        handler=_search_list
    )
    remove = search_commands.add_parser("remove", help="remove a saved search")
    remove.add_argument("id", type=int)
    remove.set_defaults(handler=_search_remove)

    collect = commands.add_parser("collect", help="run all saved searches now")
    collect.add_argument("-v", "--verbose", action="store_true")
    collect.add_argument(
        "--no-enrich", action="store_true", help="skip reading the new ads"
    )
    collect.add_argument(
        "--night",
        action="store_true",
        help="the 01:00 run: spread the searches until 05:30 (the timer's service)",
    )
    collect.set_defaults(handler=_collect)

    enrich = commands.add_parser(
        "enrich", help="read ads not read yet (ad pages and AI facts)"
    )
    enrich.add_argument("-v", "--verbose", action="store_true")
    enrich.add_argument("--limit", type=int, help="most ads to read (default: 150)")
    enrich.add_argument(
        "--live",
        action="store_true",
        help="read ads one at a time now, not in a half-price batch (can take minutes)",
    )
    enrich.add_argument(
        "--retry-failed", action="store_true", help="let the AI try failed ads again"
    )
    enrich.add_argument(
        "--refetch-ads",
        action="store_true",
        help="fetch the ad pages again (after a parser fix); keeps AI facts",
    )
    enrich.add_argument(
        "--reread",
        action="store_true",
        help="read again ads read with an older prompt (after a prompt change; costs)",
    )
    enrich.set_defaults(handler=_enrich)

    runs = commands.add_parser("runs", help="show recent collection runs")
    runs.add_argument("--limit", type=int, default=10)
    runs.set_defaults(handler=_runs)

    jobs = commands.add_parser(
        "jobs", help="show recently found jobs; the job list's upkeep"
    )
    jobs.add_argument("--limit", type=int, default=20)
    jobs.set_defaults(handler=_jobs)
    jobs_commands = jobs.add_subparsers(dest="jobs_command", required=False)
    migrate = jobs_commands.add_parser(
        "migrate",
        help="move every account's keywords and Filters job types to picked jobs",
    )
    migrate.add_argument(
        "--apply",
        action="store_true",
        help="do it (without it: only show what would change)",
    )
    migrate.set_defaults(handler=_jobs_migrate)
    unlisted = jobs_commands.add_parser(
        "unlisted", help="job titles the AI read often that the job list lacks"
    )
    unlisted.add_argument("--days", type=int, default=30)
    unlisted.add_argument("--limit", type=int, default=40)
    unlisted.set_defaults(handler=_jobs_unlisted)

    show = commands.add_parser("show", help="show one job: card, ad text, AI facts")
    show.add_argument("id", type=int)
    show.set_defaults(handler=_show)

    usage = commands.add_parser("usage", help="AI calls, tokens and estimated cost")
    usage.add_argument("--days", type=int, default=30)
    usage.add_argument(
        "--csv", action="store_true", help="print CSV, for a spreadsheet"
    )
    usage.set_defaults(handler=_usage)

    backup = commands.add_parser(
        "backup", help="copy the database to the backup folder (safe while running)"
    )
    backup.add_argument("--dir", help="backup folder (default: ~/job-finder-backups)")
    backup.add_argument("--keep", type=int, help="daily backups to keep (default: 14)")
    backup.set_defaults(handler=_backup, migrate=False)

    drill = commands.add_parser(
        "restore-drill",
        help="restore the newest backup into a temporary copy and check it opens",
    )
    drill.add_argument("--dir", help="backup folder (default: ~/job-finder-backups)")
    drill.add_argument("--backup", help="this backup file instead of the newest")
    drill.set_defaults(handler=_restore_drill, migrate=False, live_db_optional=True)

    ranked = commands.add_parser("ranked", help="jobs ranked by your preferences")
    ranked.add_argument(
        "--hidden", action="store_true", help="show the hidden pile instead"
    )
    ranked.add_argument("--limit", type=int, default=30)
    ranked.add_argument("--days", type=int, default=7, help="seen in the last N days")
    ranked.add_argument(
        "--all", action="store_true", help="also jobs you already swiped"
    )
    ranked.set_defaults(handler=_ranked)

    swipes = commands.add_parser(
        "swipes", help="your swipes: counts, mismatches, or clear them"
    )
    swipes_mode = swipes.add_mutually_exclusive_group()
    swipes_mode.add_argument(
        "--mismatches",
        action="store_true",
        help="swipes where you and the ranker disagreed",
    )
    swipes_mode.add_argument(
        "--clear", action="store_true", help="delete every swipe (asks first)"
    )
    swipes.add_argument(
        "--include-applied",
        action="store_true",
        help="with --clear: also swipes marked applied",
    )
    swipes.add_argument("--high", type=int, help="default: 75th percentile of scores")
    swipes.add_argument("--low", type=int, help="default: 25th percentile of scores")
    swipes.set_defaults(handler=_swipes)

    web = commands.add_parser(
        "web", help="serve the phone app (loopback only; tailscale serve publishes it)"
    )
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, help="default: JOB_FINDER_WEB_PORT or 8765")
    web.set_defaults(handler=_web, migrate=False)

    worker = commands.add_parser(
        "worker", help="run the AI requests the phone queues (CV import, translation)"
    )
    worker.add_argument(
        "--once", action="store_true", help="stop when the queue is empty"
    )
    worker.set_defaults(handler=_worker, migrate=False)

    prefs = commands.add_parser("prefs", help="manage your preferences")
    prefs_commands = prefs.add_subparsers(dest="prefs_command", required=True)
    prefs_commands.add_parser("list", help="list preferences").set_defaults(
        handler=_prefs_list
    )
    load = prefs_commands.add_parser(
        "import",
        help="replace all preferences with those in a TOML file"
        " (the job types set in the app too)",
    )
    load.add_argument("file")
    load.set_defaults(handler=_prefs_import)
    for name, enabled in (("enable", True), ("disable", False)):
        toggle = prefs_commands.add_parser(name, help=f"{name} one preference")
        toggle.add_argument("id", type=int)
        toggle.set_defaults(handler=_prefs_enable, enabled=enabled)

    filters = commands.add_parser("filters", help="the filters form of an account")
    filters_commands = filters.add_subparsers(dest="filters_command", required=True)
    convert = filters_commands.add_parser(
        "convert", help="turn the account's preferences into a filters form"
    )
    convert.add_argument(
        "--write",
        action="store_true",
        help="save the form (without it: only show what would change)",
    )
    convert.set_defaults(handler=_filters_convert)
    return parser


def _profile_id(args, conn: sqlite3.Connection) -> int:
    """The --account's profile id; the default account is made on first use."""
    if args.account == DEFAULT_PROFILE:
        return ensure_default_profile(conn)
    account = account_by_name(conn, args.account)
    if account is None:
        known = sorted(a.name for a in list_accounts(conn))
        raise UsageError(
            f"no account named {args.account!r} (known: {known});"
            f" add it with: job-finder account add {args.account}"
        )
    return account.id


def _account_list(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    ensure_default_profile(conn)
    conn.commit()
    now = datetime.now().astimezone()
    default = settings.ai_daily_limit_usd
    print(
        f"{'id':>4}  {'name':<12}  {'login':<26}  {'language':<8}"
        f"  {'limit':>7}  {'today':>7}"
    )
    for a in list_accounts(conn):
        own = conn.execute(
            "SELECT daily_limit_usd FROM profiles WHERE id = ?", (a.id,)
        ).fetchone()[0]
        limit = f"${default if own is None else own:.2f}" + ("*" if own is None else "")
        today = f"${account_spend_usd(conn, a.id, now=now):.2f}"
        print(
            f"{a.id:>4}  {a.name:<12}  {a.login or '—':<26}  {a.language:<8}"
            f"  {limit:>7}  {today:>7}"
        )
    return 0


def _account_add(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    ensure_default_profile(conn)  # ids stay in order: the default account comes first
    try:
        account = add_account(
            conn,
            args.name,
            login=args.login,
            language=args.language,
            cv_after_like=False,
        )
    except ValueError as exc:
        raise UsageError(str(exc)) from exc
    conn.commit()
    print(f"Added account #{account.id} {account.name!r}.")
    return 0


def _account_login(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    ensure_default_profile(conn)
    try:
        account = set_login(conn, args.name, args.login)
    except ValueError as exc:
        raise UsageError(str(exc)) from exc
    conn.commit()
    print(f"Account {account.name!r} opens for {account.login}.")
    return 0


def _account_limit(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    ensure_default_profile(conn)
    if args.default == (args.usd is not None):
        raise UsageError("give either dollars a day or --default")
    usd = None
    if args.usd is not None:
        try:
            usd = float(args.usd)
        except ValueError:
            raise UsageError(f"not a number of dollars: {args.usd!r}") from None
    try:
        account = set_daily_limit(conn, args.name, usd)
    except ValueError as exc:
        raise UsageError(str(exc)) from exc
    conn.commit()
    if usd is None:
        print(f"{account.name}: the default, ${settings.ai_daily_limit_usd:.2f} a day.")
    else:
        print(f"{account.name}: ${usd:.2f} a day.")
    return 0


def _init(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    profile_id = _profile_id(args, conn)
    added = 0
    if args.example:
        existing = {s.keyword for s in list_searches(conn, profile_id)}
        for keyword in EXAMPLE_KEYWORDS:
            if keyword not in existing:
                add_search(conn, profile_id, keyword)
                added += 1
    # Never overwrite preferences the user already has.
    example_prefs = None
    if args.example and not list_preferences(conn, profile_id):
        example_prefs = example_preferences()
        replace_preferences(conn, profile_id, example_prefs)
    conn.commit()
    print(f"Database ready: {settings.db_path}")
    if args.example:
        print(f"Added {added} example searches.")
        if example_prefs is None:
            print("Preferences already set; example not loaded.")
        else:
            print(f"Added {len(example_prefs)} example preferences.")
    return 0


def _search_add(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    try:
        search_id = add_search(
            conn, _profile_id(args, conn), args.keyword, max_pages=args.pages
        )
    except ValueError as exc:
        raise UsageError(str(exc)) from exc
    conn.commit()
    print(f"Added search #{search_id}.")
    return 0


def _search_list(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    names = {a.id: a.name for a in list_accounts(conn)}
    print(f"{'id':>4}  {'pages':>5}  {'enabled':<7}  {'account':<12}  keyword")
    for s in list_searches(conn):
        print(
            f"{s.id:>4}  {s.max_pages:>5}  {'yes' if s.enabled else 'no':<7}"
            f"  {names[s.profile_id]:<12}  {s.keyword}"
        )
    return 0


def _search_remove(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    if not remove_search(conn, _profile_id(args, conn), args.id):
        raise UsageError(f"no saved search #{args.id} in account {args.account!r}")
    conn.commit()
    print(f"Removed search #{args.id}.")
    return 0


def _collect(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    configure_logging(
        settings.log_dir, verbose=args.verbose, log_format=settings.log_format
    )
    client = make_client()
    try:
        off: set[str] = set()
        terms: dict[str, tuple[str, Terms]] = {}
        rules: list[PlaceRule] = [DEFAULT_RULE]
        owners: dict[str, str] = {}
        if sources is None:
            sources, off, terms, rules, owners = _default_sources(
                client, settings, conn
            )
        try:
            # The night run (01:00, --night) spreads its searches until 05:30; the ad
            # pages after them go at the usual spacing (pacing.py). A run by hand
            # never waits.
            requests = sum(
                pages
                for source, _keyword, pages in planned_searches(
                    conn, job_sites(sources)
                )
                if source in sources and source not in off
            )
            interval = (
                night_interval(requests, _now(), floor=settings.request_interval)
                if args.night
                else settings.request_interval
            )
            log.info("%d search pages, %.1f s apart", requests, interval)
            notes = []
            late = (
                night_late_s(requests, _now(), floor=settings.request_interval)
                if args.night
                else 0.0
            )
            if late > 0:
                # The searches still run (politely) but crowd the ad pages and the AI
                # before 07:00: fewer pages per job, or a longer night.
                notes.append(
                    Problem(
                        "warning",
                        f"The night's {requests} search pages end after 05:30, about"
                        f" {max(1, round(late / 60))} min late: fewer jobs or pages would fit.",
                        key="night_late",
                        values={
                            "pages": requests,
                            "minutes": max(1, round(late / 60)),
                        },
                    )
                )
            pace(sources, interval)
            try:
                report = run_collect(
                    conn,
                    sources,
                    now=_now,
                    off=off,
                    terms=terms,
                    rules=rules,
                    owners=owners,
                    notes=notes,
                )
            finally:
                pace(sources, None)
            enriched = None
            if not args.no_enrich:
                # Never ask a site for ad pages after it refused the searches.
                enriched = _run_enrich(
                    conn, report.run_id, settings, sources, skip=report.blocked
                )
                report.problems.extend(enriched.problems)
                report.status = enriched.status
        except Exception as exc:
            # A crash is exactly the morning that must not look quiet: alert, exit 1.
            log.exception("collect crashed")
            message = f"job-finder run crashed: {type(exc).__name__}: {exc}"
            print(message, file=sys.stderr)
            if settings.discord_webhook_url:
                send_discord(settings.discord_webhook_url, message, client=client)
            return 1
        print(f"Run #{report.run_id}: {report.status}")
        print(f"New jobs: {report.new_postings}, already seen: {report.seen_postings}")
        if report.applied:
            print(f"Marked {report.applied} job(s) applied from confirmation emails")
        if enriched is not None:
            print(_enrich_summary(enriched))
        for problem in report.problems:
            print(f"  [{problem.level}] {problem.message}")
        if report.status != "ok" and settings.discord_webhook_url:
            send_discord(
                settings.discord_webhook_url, format_alert(report), client=client
            )
        cost_url = settings.discord_cost_webhook_url or settings.discord_webhook_url
        try:
            costs = cost_message(conn, now=_now(), cap_usd=settings.ai_monthly_cap_usd)
        except Exception:
            # The cost note is extra: it must never turn a good run into a failed one.
            log.exception("cost message failed")
            costs = None
        if cost_url and costs:
            send_discord(cost_url, costs, client=client)
    finally:
        client.close()
    return 1 if report.status == "failed" else 0


def _enrich(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    configure_logging(
        settings.log_dir, verbose=args.verbose, log_format=settings.log_format
    )
    client = make_client()
    try:
        if sources is None:
            sources, *_ = _default_sources(client, settings, conn)
        if args.refetch_ads:
            since = _now().date() - timedelta(days=settings.detail_days)
            # Jobs every account's card rules hide are not fetched again: keep
            # their text.
            pref_sets = card_check_sets(conn)
            keep = {
                row["id"]
                for row in refetchable_postings(conn, since=since)
                if hidden_for_everyone(job_view(row, None, None), pref_sets)
            }
            cleared = forget_ad_texts(conn, since=since, keep=keep)
            conn.commit()
            print(f"Ad texts cleared for re-fetch: {cleared}")
        if args.retry_failed:
            pref_sets = enabled_preference_sets(conn)
            version = prompt_version_for(union_role_families(pref_sets))
            removed = delete_failed(conn, prompt_version=version)
            conn.commit()
            print(f"Failed AI extractions cleared for retry: {removed}")
        run_id = start_run(conn, started_at=_now())
        enriched = _run_enrich(
            conn,
            run_id,
            settings,
            sources,
            limit=args.limit,
            batch=not args.live,
            reread=args.reread,
        )
    finally:
        client.close()
    print(f"Run #{run_id}: {enriched.status}")
    print(_enrich_summary(enriched))
    for problem in enriched.problems:
        print(f"  [{problem.level}] {problem.message}")
    return 1 if enriched.status == "failed" else 0


def _default_sources(
    client: httpx.Client, settings: Settings, conn: sqlite3.Connection
) -> tuple[
    dict[str, Collector],
    set[str],
    dict[str, tuple[str, Terms]],
    list[PlaceRule],
    dict[str, str],
]:
    """The adapters sources.toml turns on, the names of those it leaves off, the
    display name and terms of each one on (for the run log), every profile's place
    rule (the default one without [profiles.*]), and each profile's email address
    (address -> profile name) for application confirmations."""
    specs = available()
    try:
        config = load_config(settings.sources_path, specs)
    except SourceConfigError as exc:
        raise UsageError(str(exc)) from exc
    ensure_default_profile(conn)
    known = profile_names(conn)
    for name in config.profiles:
        if name not in known:
            raise UsageError(
                f"{settings.sources_path.name}: no profile named {name!r}"
                f" (known: {sorted(known)});"
                f" add it with: job-finder account add {name}"
            )
    enabled = config.sources
    # One fetcher for searches and ad pages: the spacing between requests holds across both.
    fetcher = PoliteFetcher(
        client, min_interval=settings.request_interval, retry_wait=settings.retry_wait
    )
    for name in enabled:
        terms = specs[name].terms
        if terms.forbidden:
            # Visible, not allowed: the choice stays the user's, in their own config.
            notice = (
                f"{specs[name].display_name} is on in {settings.sources_path.name};"
                f" its terms status: {terms.status}"
            )
            print(notice)
            log.warning(notice)
    try:
        sources = {
            name: specs[name].build(fetcher, cfg) for name, cfg in enabled.items()
        }
    except SourceConfigError as exc:  # e.g. a setting of the wrong type, no password
        raise UsageError(f"{settings.sources_path.name}: {exc}") from exc
    terms = {name: (specs[name].display_name, specs[name].terms) for name in enabled}
    rules = [p.rule for p in config.profiles.values()] or [DEFAULT_RULE]
    owners = {p.email: p.name for p in config.profiles.values() if p.email}
    return sources, set(specs) - set(enabled), terms, rules, owners


def _run_enrich(
    conn: sqlite3.Connection,
    run_id: int,
    settings: Settings,
    sources: Mapping[str, Collector | Source],
    *,
    skip: Collection[str] = (),
    limit: int | None = None,
    batch: bool = True,
    reread: bool = False,
) -> EnrichReport:
    # The AI reads every account's job types; only the card check waits for confirmed.
    pref_sets = card_check_sets(conn)
    families = union_role_families(enabled_preference_sets(conn))
    extractor = None
    if settings.anthropic_api_key:
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        extractor = ClaudeExtractor(
            client,
            model=settings.extract_model,
            families=families,
            english=settings.translate == "api",
        )
    translate = None
    if settings.translate == "subscription":
        translate = partial(
            ask_subscription,
            settings.extract_model,
            claude_bin=settings.claude_bin,
            config_dir=settings.claude_config_dir,
        )
    return run_enrich(
        conn,
        run_id,
        {name: s for name, s in sources.items() if isinstance(s, DetailSource)},
        extractor,
        now=_now,
        since=_now().date() - timedelta(days=settings.detail_days),
        max_details=limit or settings.max_details,
        skip_sources=skip,
        pref_sets=pref_sets,
        batch=batch,
        reread=reread,
        translate=translate,
    )


def _enrich_summary(report: EnrichReport) -> str:
    d, x = report.details, report.extraction
    ai = (
        f"{x.extracted} (failed {x.failed}, errors {x.errors})"
        if x
        else "off (no API key)"
    )
    skipped = f"; skipped by card rules: {d.skipped_card}" if d.skipped_card else ""
    if d.from_alert:
        skipped += f"; from alert emails: {d.from_alert}"
    if d.from_feed:
        skipped += f"; from feed: {d.from_feed}"
    if w := report.translation:
        skipped += f"; translated: {w.translated} (left {w.missed})"
    return (
        f"Ads read: {d.fetched}, closed: {d.closed}, failed: {d.failed}; AI facts: {ai}"
        + skipped
    )


def _now() -> datetime:
    return datetime.now().astimezone()


def _runs(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    for run in recent_runs(conn, limit=args.limit):
        problems = "; ".join(p["message"] for p in json.loads(run["problems"]))
        print(
            f"#{run['id']}  {run['started_at']}  {run['status']:<7}  "
            f"new {run['new_postings']}, seen {run['seen_postings']}, "
            + (f"outside {run['cards_outside']}, " if run["cards_outside"] else "")
            + f"ads {run['ads_fetched']}, AI {run['facts_extracted']}"
            + (f"  - {problems}" if problems else "")
        )
    return 0


def _jobs_migrate(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    known = load_jobs()
    moves = plan_moves(conn)
    if not moves:
        print("Nothing to move: no account has keywords or Filters job types.")
        return 0
    for move in moves:
        print(f"{move.name}:")
        for text, ids in move.kept:
            print(f"  {text} → {', '.join(known[i].en for i in ids)}")
        if move.removed:
            print(f"  removed: {', '.join(move.removed)}")
        print(f"  jobs afterwards: {', '.join(known[i].en for i in move.jobs) or '-'}")
        for label in move.family_rules:
            print(
                f'{move.name}: still has the job type rule "{label}": its +3/-8 adds to'
                " the picked jobs'; turn it off with `job-finder prefs disable`"
            )
    if not args.apply:
        print("Dry run: nothing changed. Add --apply to move them.")
        return 0
    for move in moves:
        apply_move(conn, move)
    print(f"Moved {len(moves)} account(s).")
    return 0


def _jobs_unlisted(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    since = datetime.now().astimezone() - timedelta(days=args.days)
    found = unlisted_job_types(conn, since, args.limit)
    if not found:
        print(f"Every job type read in the last {args.days} days is on the list.")
        return 0
    print(f"Job types read in the last {args.days} days that no list job names:")
    for job_type, count in found:
        print(f"{count:>5}  {job_type}")
    print(f"Add the good ones to {JOBS_TOML.name} (src/job_finder/data/) and deploy.")
    return 0


def _jobs(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    for job in recent_postings(conn, limit=args.limit):
        details = " | ".join(
            part
            for part in (job["company"], job["location"], job["experience"])
            if part
        )
        # posted = the date on the ad; found = the run that first saw it (sort order).
        posted = job["posted_on"] or job["posted_text"] or "?"
        print(
            f"#{job['id']}  posted {posted} · found {job['first_seen']}  {job['title']}"
            + (f"  ({details})" if details else "")
        )
        print(f"            {job['url']}")
    return 0


def _show(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    job = get_posting(conn, args.id)
    if job is None:
        raise UsageError(f"no job with id {args.id}")
    print(f"#{job['id']}  {job['title']}")
    for label, value in (
        ("company", job["company"]),
        ("location", job["location"]),
        ("experience", job["experience"]),
        ("salary", job["salary"]),
        ("card", " · ".join(json.loads(job["requirements"]))),
        ("tags", ", ".join(json.loads(job["tags"]))),
        ("posted", job["posted_on"] or job["posted_text"]),
        ("found", f"{job['first_seen']}, last seen {job['last_seen']}"),
        ("closed", job["closed_at"]),
        ("duplicate of", job["duplicate_of"] and f"#{job['duplicate_of']}"),
        ("url", job["url"]),
    ):
        if value:
            print(f"  {label}: {value}")

    detail = get_detail(conn, args.id)
    if detail is None:
        print("\nad: not read yet")
    elif detail["status"] != "ok":
        print(f"\nad: failed {detail['attempts']}x ({detail['error']})")
    else:
        print(f"\nad (read {detail['fetched_at']}):\n{detail['text']}")

    extraction = latest_extraction(conn, args.id)
    if extraction is None:
        print("\nfacts: none (card fields used)")
    else:
        facts = json.dumps(
            json.loads(extraction["facts"]), ensure_ascii=False, indent=2
        )
        print(
            f"\nfacts ({extraction['model']}, {extraction['prompt_version']}):\n{facts}"
        )

    prefs = account_preferences(conn, _profile_id(args, conn))
    if prefs:
        ad_text, address, page_posted_on = None, None, None
        if detail is not None and detail["status"] == "ok":
            ad_text, address = detail["text"], json.loads(detail["structured"])
            page_posted_on = detail["posted_on"]
        view = job_view(
            job,
            ad_text,
            latest_facts(conn, args.id),
            address,
            today=_now().date(),
            page_posted_on=page_posted_on,
            families_read=families_read(conn),
            # As the feed: an ad found by one of my jobs' keywords is pushed down less.
            found_by=posting_keywords(conn, [args.id]).get(args.id, frozenset()),
        )
        ranking = rank(view, prefs)
        state = "hidden, " if ranking.hidden else ""
        print(f"\nranking: {state}score {ranking.score:+d}")
        for reason in ranking.reasons:
            print(f"  {reason}")
    return 0


def _ranked(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    profile_id = _profile_id(args, conn)
    prefs = account_preferences(conn, profile_id)
    if not prefs:
        print(
            "No preferences yet. Import some with: job-finder prefs import <file.toml>"
            "  (example: src/job_finder/examples/it_support_preferences.toml)"
        )
    feed = ranked_jobs(
        conn,
        profile_id,
        prefs,
        now=_now(),
        seen_days=args.days,
        include_swiped=args.all,
    )
    visible, hidden = feed.visible, feed.hidden
    shown = hidden if args.hidden else visible
    for row, view, ranking in shown[: args.limit]:
        company = f" - {row['company']}" if row["company"] else ""
        where = f" · {row['location']}" if row["location"] else ""
        posted = row["posted_on"] or row["posted_text"] or "?"
        print(
            f"{ranking.score:+5d}  #{row['id']}  {row['title']}{company}{where}"
            f" · posted {posted}"
        )
        why = " · ".join(str(r) for r in ranking.reasons) or "no matching preferences"
        print(f"         {why}   [facts: {view.facts_source}]")
        print(f"         {row['url']}")
    print(f"{len(visible)} shown, {len(hidden)} hidden (job-finder ranked --hidden)")
    return 0


def _clear_swipes(
    conn: sqlite3.Connection, profile_id: int, *, include_applied: bool
) -> int:
    counts = swipe_counts(conn, profile_id)
    if counts.applied and not include_applied:
        raise UsageError(
            f"{counts.applied} swipe(s) marked applied: those are real data;"
            " add --include-applied to clear them too"
        )
    answer = input(
        f"Clear {counts.liked} liked ({counts.applied} applied)"
        f" and {counts.passed} passed? [y/N] "
    )
    if answer.strip().casefold() not in ("y", "yes"):
        print("Nothing cleared.")
        return 0
    cleared = clear_decisions(conn, profile_id, include_applied=include_applied)
    conn.commit()
    checkpoint_wal(conn)  # their tailored CVs leave no copy in the WAL
    print(f"Cleared {cleared} swipes.")
    return 0


# Fewer swipes than this make quartile thresholds a rough guess.
ROUGH_BELOW = 10


def _swipes(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    profile_id = _profile_id(args, conn)
    rows = all_decisions(conn, profile_id)
    decisions = [snapshot_from_row(row) for row in rows]
    if not decisions:
        print("No swipes yet. Swipe some jobs in the phone app first.")
        return 0
    if args.clear:
        return _clear_swipes(conn, profile_id, include_applied=args.include_applied)
    if not args.mismatches:
        counts = swipe_counts(conn, profile_id)
        print(
            f"{counts.liked} liked ({counts.rescued} rescued), {counts.passed} passed,"
            f" {counts.applied} applied  (job-finder swipes --mismatches)"
        )
        return 0

    quartile_high, quartile_low = default_thresholds([d.score for d in decisions])
    high = quartile_high if args.high is None else args.high
    low = quartile_low if args.low is None else args.low
    print(
        f"Thresholds: high ≥ {high} ({'quartile' if args.high is None else 'given'}),"
        f" low ≤ {low} ({'quartile' if args.low is None else 'given'})"
    )
    if len(decisions) < ROUGH_BELOW:
        print(f"Only {len(decisions)} swipes so far: the thresholds are rough.")
    prefs = account_preferences(conn, profile_id)
    # Ranked as of each swipe's day: an ad that aged since is not a mismatch.
    swiped_on = {
        row["posting_id"]: datetime.fromisoformat(row["decided_at"]).date()
        for row in rows
    }
    current = current_rankings(conn, swiped_on, prefs)
    report = mismatches(decisions, current, high=high, low=low)
    print()
    for line in format_report(report, fingerprint=prefs_fingerprint(prefs)):
        print(line)
    return 0


def _prefs_list(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    print(f"{'id':>4}  {'on':<3}  {'action':<9}  {'weight':>6}  {'group':<10}  label")
    for p in list_preferences(conn, _profile_id(args, conn)):
        weight = "-" if p.action == "hide" else str(p.weight)
        print(
            f"{p.id:>4}  {'yes' if p.enabled else 'no':<3}  {p.action:<9}  "
            f"{weight:>6}  {p.group:<10}  {p.label}"
        )
    return 0


def _refuse_with_form(conn: sqlite3.Connection, profile_id: int) -> None:
    form, _ = get_form(conn, profile_id)
    if form is not None:
        raise UsageError(
            "the filters for this account are set in the app; the next save there"
            " would undo this (to change them, use the Filters screen)"
        )


def _filters_convert(
    args, conn: sqlite3.Connection, settings: Settings, sources
) -> int:
    profile_id = _profile_id(args, conn)
    _refuse_with_form(conn, profile_id)
    current = list_preferences(conn, profile_id, enabled_only=True)
    form, notes = form_from_preferences(current)
    new_rules = form_preferences(form)
    print("The form:")
    print(
        f"  places: {', '.join(form.settlements + form.counties) or '-'}"
        f"{' (remote ok)' if form.remote_ok else ''}"
    )
    print(f"  job types: {', '.join(form.job_types) or '-'}")
    years = f", up to {form.max_years} years" if form.max_years else ""
    print(f"  level: {form.level or '-'}{years}")
    print(f"  languages: {', '.join(form.languages) or '-'}")
    print(f"  hidden title words: {', '.join(form.hide_titles) or '-'}")
    print(f"  hide student jobs: {'yes' if form.hide_students else 'no'}")
    if form.hide_students:
        print(f"  student words: {', '.join(form.student_words) or '-'}")
    # A kept rule is found again by its meaning (match, action, negation).
    changes = []
    for old in current:
        for new in new_rules:
            if (old.match, old.action, old.negate) == (
                new.match,
                new.action,
                new.negate,
            ):
                if old.weight != new.weight:
                    changes.append(f"{old.label}: {old.weight} -> {new.weight}")
                break
    if notes:
        print("Dropped:")
        for note in notes:
            print(f"  {note}")
        print(
            "  (a skills rule or an education rule listed here is not lost: both"
            " come back live from the approved CV)"
        )
    if changes:
        print("Points change:")
        for change in changes:
            print(f"  {change}")
    if not args.write:
        print("Dry run: nothing saved. Add --write to save this form.")
        return 0
    if not current:
        raise UsageError(
            "this account has no enabled rules: nothing to convert"
            " (set the filters in the app)"
        )
    save_form(conn, profile_id, form, "confirmed")
    conn.commit()
    print("Saved; the account's rules now come from the form.")
    return 0


def _prefs_import(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    try:
        prefs = load_preferences_file(Path(args.file))
    except OSError as exc:
        raise UsageError(f"cannot read {args.file}: {exc.strerror}") from exc
    except PreferenceError as exc:
        raise UsageError(str(exc)) from exc
    profile_id = _profile_id(args, conn)
    _refuse_with_form(conn, profile_id)
    # The file is the whole list: preferences missing from it are removed.
    replaced = replace_preferences(conn, profile_id, prefs)
    set_filter_state(conn, profile_id, "confirmed")
    conn.commit()
    print(f"Imported {len(prefs)} preferences (replaced {replaced}).")
    return 0


def _prefs_enable(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    profile_id = _profile_id(args, conn)
    _refuse_with_form(conn, profile_id)
    if not set_enabled(conn, profile_id, args.id, args.enabled):
        raise UsageError(f"no preference #{args.id} in account {args.account!r}")
    conn.commit()
    state = "enabled" if args.enabled else "disabled (until the next prefs import)"
    print(f"Preference #{args.id} {state}.")
    return 0


LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def _worker(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    # Like web, the worker never migrates: `job-finder init` does, deliberately.
    version = schema_version(conn)
    if version != LATEST_VERSION:
        raise UsageError(
            f"the database is at schema version {version}, this code needs"
            f" {LATEST_VERSION}: run `job-finder init` to migrate"
        )
    if not settings.anthropic_api_key:
        raise UsageError("the worker needs ANTHROPIC_API_KEY (in .env)")
    from job_finder.brief import BriefWriter
    from job_finder.cv.ai import CvReader, SubscriptionTailor, Tailor
    from job_finder.cv.style import load_style
    from job_finder.extract.heading import ClaudeHeadingReader
    from job_finder.worker import run_worker

    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    reader = CvReader(client, model=settings.cv_model)
    tailor = Tailor(client, model=settings.tailor_model)
    free_tailor = None
    briefs = None
    if settings.free_cv_logins:
        briefs = BriefWriter(
            partial(
                ask_subscription,
                settings.extract_model,
                claude_bin=settings.claude_bin,
                config_dir=settings.claude_config_dir,
            )
        )
        free_tailor = SubscriptionTailor(
            tailor,
            claude_bin=settings.claude_bin,
            config_dir=settings.claude_config_dir,
        )
        logging.getLogger(__name__).info(
            "tailored CVs of %s through Claude Code (%s)",
            ", ".join(settings.free_cv_logins),
            shutil.which(settings.claude_bin) or f"{settings.claude_bin}: not found",
        )
    style = load_style(settings.cv_style_path)

    def facts_for(families):
        # Built per added job: the role families change when someone edits Filters.
        return ClaudeExtractor(client, model=settings.extract_model, families=families)

    return run_worker(
        conn,
        settings,
        once=args.once,
        reader=reader,
        tailor=tailor,
        style=style,
        facts_for=facts_for,
        heading=ClaudeHeadingReader(client, model=settings.extract_model),
        free_tailor=free_tailor,
        briefs=briefs,
    )


def _web(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    # The login header can be trusted only on loopback, where just `tailscale serve`
    # (or a process on the Asus itself) can reach the app.
    if args.host not in LOOPBACK_HOSTS:
        raise UsageError(
            f"web only listens on 127.0.0.1, localhost or ::1, not {args.host}"
            " (tailscale serve publishes it on the tailnet)"
        )
    version = schema_version(conn)
    if version != LATEST_VERSION:
        raise UsageError(
            f"the database is at schema version {version}, this code needs"
            f" {LATEST_VERSION}: run `job-finder init` to migrate"
        )
    # The login picks the account: with none set, nobody would be let in.
    if not any(a.login for a in list_accounts(conn)):
        raise UsageError(
            "no account has a login:"
            " run job-finder account login default <your Tailscale login>"
        )
    import uvicorn

    from job_finder.web.app import create_app

    # Logs go to stderr (the journal on the Asus): logs/ is read-only for the web unit.
    uvicorn.run(
        create_app(settings),
        host=args.host,
        port=args.port or settings.web_port,
        workers=1,
        proxy_headers=False,
    )
    return 0


def _backup(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    backup_dir = Path(args.dir).expanduser() if args.dir else settings.backup_dir
    keep = args.keep if args.keep is not None else settings.backup_keep
    if keep < 1:
        raise UsageError("--keep must be at least 1")
    try:
        result = backup_database(conn, backup_dir, today=_now().date(), keep=keep)
    except (BackupError, OSError, sqlite3.Error) as exc:
        # An unattended backup that fails must not fail quietly.
        message = f"job-finder backup failed: {type(exc).__name__}: {exc}"
        print(message, file=sys.stderr)
        if settings.discord_webhook_url:
            client = make_client()
            try:
                send_discord(settings.discord_webhook_url, message, client=client)
            finally:
                client.close()
        return 1
    size_mb = result.path.stat().st_size / 1_000_000
    print(
        f"Backup: {result.path} ({size_mb:.1f} MB); removed {len(result.removed)} old"
    )
    return 0


def _restore_drill(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    """The backup drill (docs/restore.md): a backup is only as good as a restore."""
    backup_dir = Path(args.dir).expanduser() if args.dir else settings.backup_dir
    path = Path(args.backup).expanduser() if args.backup else newest_backup(backup_dir)
    if path is None or not path.is_file():
        return _drill_failed(settings, f"no backup to restore in {backup_dir}")
    with tempfile.TemporaryDirectory(prefix="job-finder-drill-") as work:
        result = restore_drill(path, Path(work))
    if not result.ok:
        return _drill_failed(settings, f"{path.name}: {result.problem}")
    print(f"Restore drill: OK ({path.name}, schema {result.schema})")
    live_tables = (
        {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if conn is not None
        else set()
    )
    for table, count in result.counts.items():
        live = (
            conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            if conn is not None and table in live_tables
            else "none"
        )
        print(f"  {table}: {count} (live: {live})")
    return 0


def _drill_failed(settings: Settings, problem: str) -> int:
    # Unattended (a monthly timer, say), a failed drill must not fail quietly.
    message = f"job-finder restore drill failed: {problem}"
    print(message, file=sys.stderr)
    if settings.discord_webhook_url:
        client = make_client()
        try:
            send_discord(settings.discord_webhook_url, message, client=client)
        finally:
            client.close()
    return 1


def _usage(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    since = (_now().date() - timedelta(days=args.days)).isoformat()
    rows = usage_rows(conn, since=since)
    if args.csv:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(CSV_HEADER)
        for row in rows:
            cost = row_usd(row)
            writer.writerow([*(row[name] for name in CSV_HEADER[:-1]), f"{cost:.4f}"])
        return 0
    total = 0.0
    for row in rows:
        cost = row_usd(row)
        total += cost
        print(
            f"{row['day']}  {row['purpose']}  {row['model']}  calls {row['calls']}"
            f"  failed {row['failed']}  in {row['input_tokens']:,}"
            f"  out {row['output_tokens']:,}"
            f"  cache w/r {row['cache_write_tokens']:,}/{row['cache_read_tokens']:,}"
            f"  ≈ ${cost:.4f} (estimate)"
        )
    print(f"Total for the last {args.days} days ≈ ${total:.4f} (estimate)")
    return 0
