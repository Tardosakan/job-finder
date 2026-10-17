"""The `job-finder` command."""

import argparse
import json
import logging
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime

from job_finder.config import Settings, load_settings
from job_finder.db import open_db
from job_finder.db.postings import recent_postings
from job_finder.db.runs import recent_runs
from job_finder.db.searches import (
    EXAMPLE_KEYWORDS,
    add_search,
    ensure_default_profile,
    list_searches,
    remove_search,
)
from job_finder.http import PoliteFetcher, make_client
from job_finder.logging_setup import configure_logging
from job_finder.notify import format_alert, send_discord
from job_finder.pipeline import run_collect
from job_finder.sources.base import Source
from job_finder.sources.profession import ProfessionSource

log = logging.getLogger(__name__)


class UsageError(Exception):
    """Bad input from the user: printed to stderr, exit code 2."""


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    sources: Mapping[str, Source] | None = None,
) -> int:
    args = _parser().parse_args(argv)
    settings = settings or load_settings()
    conn = open_db(settings.db_path)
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
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="create the database")
    init.add_argument(
        "--example", action="store_true", help="add the example IT searches"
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
    collect.set_defaults(handler=_collect)

    runs = commands.add_parser("runs", help="show recent collection runs")
    runs.add_argument("--limit", type=int, default=10)
    runs.set_defaults(handler=_runs)

    jobs = commands.add_parser("jobs", help="show recently found jobs")
    jobs.add_argument("--limit", type=int, default=20)
    jobs.set_defaults(handler=_jobs)
    return parser


def _init(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    profile_id = ensure_default_profile(conn)
    added = 0
    if args.example:
        existing = {s.keyword for s in list_searches(conn, profile_id)}
        for keyword in EXAMPLE_KEYWORDS:
            if keyword not in existing:
                add_search(conn, profile_id, keyword)
                added += 1
    conn.commit()
    print(f"Database ready: {settings.db_path}")
    if args.example:
        print(f"Added {added} example searches.")
    return 0


def _search_add(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    try:
        search_id = add_search(
            conn, ensure_default_profile(conn), args.keyword, max_pages=args.pages
        )
    except ValueError as exc:
        raise UsageError(str(exc)) from exc
    conn.commit()
    print(f"Added search #{search_id}.")
    return 0


def _search_list(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    print(f"{'id':>4}  {'pages':>5}  {'enabled':<7}  keyword")
    for s in list_searches(conn):
        print(
            f"{s.id:>4}  {s.max_pages:>5}  {'yes' if s.enabled else 'no':<7}  {s.keyword}"
        )
    return 0


def _search_remove(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    if not remove_search(conn, args.id):
        raise UsageError(f"no saved search with id {args.id}")
    conn.commit()
    print(f"Removed search #{args.id}.")
    return 0


def _collect(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    configure_logging(settings.log_dir, verbose=args.verbose)
    client = make_client()
    try:
        if sources is None:
            fetcher = PoliteFetcher(
                client,
                min_interval=settings.request_interval,
                retry_wait=settings.retry_wait,
            )
            sources = {ProfessionSource.name: ProfessionSource(fetcher)}
        try:
            report = run_collect(conn, sources, now=lambda: datetime.now().astimezone())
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
        for problem in report.problems:
            print(f"  [{problem.level}] {problem.message}")
        if report.status != "ok" and settings.discord_webhook_url:
            send_discord(
                settings.discord_webhook_url, format_alert(report), client=client
            )
    finally:
        client.close()
    return 1 if report.status == "failed" else 0


def _runs(args, conn: sqlite3.Connection, settings: Settings, sources) -> int:
    for run in recent_runs(conn, limit=args.limit):
        problems = "; ".join(p["message"] for p in json.loads(run["problems"]))
        print(
            f"#{run['id']}  {run['started_at']}  {run['status']:<7}  "
            f"new {run['new_postings']}, seen {run['seen_postings']}"
            + (f"  - {problems}" if problems else "")
        )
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
            f"posted {posted} · found {job['first_seen']}  {job['title']}"
            + (f"  ({details})" if details else "")
        )
        print(f"            {job['url']}")
    return 0
