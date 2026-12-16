"""After collection: read each new posting's full ad, then its facts by AI."""

import json
import logging
import sqlite3
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import partial
from typing import Any

from job_finder.db.details import (
    alert_detail_candidates,
    feed_detail_candidates,
    mark_closed,
    pending_details,
    save_detail,
    save_detail_failure,
)
from job_finder.db.extractions import log_ai_call, pending_extractions, save_extraction
from job_finder.db.postings import mark_duplicates
from job_finder.db.runs import record_enrich
from job_finder.extract.ai import (
    AdInput,
    BatchExtractor,
    BatchNotStarted,
    ExtractionInvalid,
    ExtractorUnavailable,
    FactExtractor,
    Usage,
    good_versions,
)
from job_finder.extract.facts import Facts
from job_finder.health import Problem, evaluate_enrich
from job_finder.rank.prefs import Preference
from job_finder.rank.ranker import hidden_for_everyone, job_view
from job_finder.sources.base import AdDetail, AdGone, DetailSource, SourceBlocked
from job_finder.translate import Ask, TranslateStats, translate_pending

log = logging.getLogger(__name__)

EXTRACT_ATTEMPTS = 2  # an invalid answer is retried once
MAX_ERRORS_IN_ROW = 3  # API errors in a row that end extraction for this run


@dataclass
class DetailStats:
    fetched: int = 0
    failed: int = 0
    closed: int = 0
    skipped_card: int = 0
    blocked: dict[str, int] = field(default_factory=dict)
    from_alert: int = (
        0  # alert emails' texts used because their source fetches no pages
    )
    from_feed: int = 0  # job boards' feed texts: the feed is the ad, no page fetched


def fetch_details(
    conn: sqlite3.Connection,
    sources: Mapping[str, DetailSource],
    *,
    now: Callable[[], datetime],
    since: date,
    limit: int,
    skip_sources: Collection[str] = (),
    pref_sets: Sequence[Sequence[Preference]] = (),
) -> DetailStats:
    stats = DetailStats()
    tried = 0
    # No SQL limit: ads hidden by card rules must not use up the per-run budget.
    for posting in pending_details(conn, since=since, limit=-1):
        if tried >= limit:
            break
        source = sources.get(posting["source"])
        if (
            source is None
            or source.name in skip_sources
            or source.name in stats.blocked
        ):
            continue
        if hidden_for_everyone(job_view(posting, None, None), pref_sets):
            stats.skipped_card += (
                1  # nothing stored: disabling the rule makes it pending again
            )
            continue
        tried += 1
        try:
            detail = source.fetch_ad(posting["url"])
        except AdGone:
            mark_closed(conn, posting["id"], closed_on=now().date())
            stats.closed += 1
        except SourceBlocked as exc:
            log.warning(
                "%s blocked ad pages with HTTP %d", source.name, exc.status_code
            )
            stats.blocked[source.name] = exc.status_code
        except Exception as exc:
            # One odd page (or a parser bug) must not cost the other ads.
            log.exception("could not read ad %s", posting["url"])
            save_detail_failure(
                conn, posting["id"], f"{type(exc).__name__}: {exc}", fetched_at=now()
            )
            stats.failed += 1
        else:
            save_detail(conn, posting["id"], detail, fetched_at=now())
            stats.fetched += 1
        conn.commit()  # keep finished ads even if a later one crashes the run
    return stats


def details_from_alerts(
    conn: sqlite3.Connection,
    sources: Mapping[str, DetailSource],
    *,
    now: Callable[[], datetime],
    since: date,
    pref_sets: Sequence[Sequence[Preference]] = (),
) -> int:
    """The email's text as the ad text, for postings whose source fetches no ad pages.

    Ad pages are fetched only while the source's own adapter is on (docs/roadmap.md
    §4.2). If it is turned on later, the page replaces this text.
    """
    used = 0
    for posting in alert_detail_candidates(conn, since=since):
        if posting["source"] in sources:
            continue  # its page will be fetched
        if hidden_for_everyone(job_view(posting, None, None), pref_sets):
            continue  # same rule as pages: a hidden job is not read
        detail = AdDetail(posting["alert_text"], None, None, {})
        save_detail(conn, posting["id"], detail, fetched_at=now(), origin="alert")
        used += 1
    conn.commit()
    return used


def details_from_feeds(
    conn: sqlite3.Connection,
    *,
    now: Callable[[], datetime],
    since: date,
    pref_sets: Sequence[Sequence[Preference]] = (),
) -> int:
    """A job board's feed text as the ad text: stored like a page, never requested."""
    used = 0
    for posting in feed_detail_candidates(conn, since=since):
        if hidden_for_everyone(job_view(posting, None, None), pref_sets):
            continue  # same rule as pages: a hidden job is not read
        # The card's fields under the page's JSON-LD names, for the AI's "Page data".
        structured = {
            "addressLocality": posting["location"],
            "employmentType": ", ".join(json.loads(posting["employment"])),
            "occupationalCategory": ", ".join(json.loads(posting["categories"])),
        }
        detail = AdDetail(
            posting["feed_text"], None, None, {k: v for k, v in structured.items() if v}
        )
        save_detail(conn, posting["id"], detail, fetched_at=now())
        used += 1
    conn.commit()
    return used


@dataclass
class ExtractStats:
    extracted: int = 0
    failed: int = 0  # answered invalidly twice: a failed row, not retried
    errors: int = 0  # API errors: no row, retried on a later run
    stopped: str | None = None


def extract_pending(
    conn: sqlite3.Connection,
    extractor: FactExtractor,
    *,
    run_id: int | None,
    now: Callable[[], datetime],
    limit: int,
    batch: bool = False,
    reread: bool = False,
) -> ExtractStats:
    """Read the pending ads' facts: one call per ad, or (batch) one Message Batch for
    all of them at half price, with a live retry for an unusable batch answer.

    reread: also the ads read with an older prompt that is still good (STILL_GOOD)."""
    version = extractor.prompt_version
    pending = pending_extractions(
        conn,
        prompt_version=version,
        limit=limit,
        also_good=() if reread else good_versions(version),
    )
    if batch and isinstance(extractor, BatchExtractor):
        return _extract_batched(conn, extractor, pending, run_id=run_id, now=now)
    return _extract_live(conn, extractor, pending, run_id=run_id, now=now)


def _extract_live(
    conn: sqlite3.Connection,
    extractor: FactExtractor,
    pending: Sequence[sqlite3.Row],
    *,
    run_id: int | None,
    now: Callable[[], datetime],
) -> ExtractStats:
    """One call per ad; stops at a fatal error or MAX_ERRORS_IN_ROW in a row."""
    stats = ExtractStats()
    errors_in_row = 0
    for row in pending:
        log_call = partial(
            _log_call, conn, extractor, run_id, row["posting_id"], now, "extract"
        )
        try:
            facts, error = _extract_one(extractor, row, log_call)
        except ExtractorUnavailable as exc:
            log.warning("AI extraction unavailable: %s", exc.reason)
            log_call("error", Usage(0, 0), exc.reason)
            stats.errors += 1
            errors_in_row += 1
            if exc.fatal:
                stats.stopped = exc.reason
                return stats
            if errors_in_row >= MAX_ERRORS_IN_ROW:
                stats.stopped = (
                    f"{MAX_ERRORS_IN_ROW} API errors in a row (last: {exc.reason})"
                )
                return stats
            continue
        errors_in_row = 0
        _save(conn, extractor, row["posting_id"], facts, error, now, stats)
    return stats


def _extract_batched(
    conn: sqlite3.Connection,
    extractor: BatchExtractor,
    pending: Sequence[sqlite3.Row],
    *,
    run_id: int | None,
    now: Callable[[], datetime],
) -> ExtractStats:
    """One batch for every pending ad. An ad without an answer stays pending."""
    stats = ExtractStats()
    if not pending:
        return stats
    try:
        results = extractor.extract_batch(
            {row["posting_id"]: ad_input(row) for row in pending}
        )
    except ExtractorUnavailable as exc:
        _log_call(
            conn,
            extractor,
            run_id,
            None,
            now,
            "extract_batch",
            "error",
            Usage(0, 0),
            exc.reason,
        )
        if isinstance(exc, BatchNotStarted):
            # Nothing was sent or paid for: read them one at a time instead.
            log.warning("AI batch not started (%s): reading one at a time", exc.reason)
            return _extract_live(conn, extractor, pending, run_id=run_id, now=now)
        log.warning("AI batch unavailable: %s", exc.reason)
        stats.errors += 1
        stats.stopped = exc.reason
        return stats
    unanswered = sum(1 for row in pending if row["posting_id"] not in results)
    if unanswered:
        log.warning("%d ads without an answer stay pending", unanswered)
    for row in pending:
        pid = row["posting_id"]
        result = results.get(pid)
        if result is None:
            stats.errors += 1
            continue
        if isinstance(result, ExtractionInvalid):
            _log_call(
                conn,
                extractor,
                run_id,
                pid,
                now,
                "extract_batch",
                "invalid",
                result.usage,
            )
            log_call = partial(_log_call, conn, extractor, run_id, pid, now, "extract")
            try:
                facts, error = _extract_one(
                    extractor,
                    row,
                    log_call,
                    attempts=EXTRACT_ATTEMPTS - 1,
                    reason=result.reason,
                )
            except ExtractorUnavailable as exc:
                log.warning("AI extraction unavailable: %s", exc.reason)
                log_call("error", Usage(0, 0), exc.reason)
                stats.errors += 1
                if exc.fatal:
                    stats.stopped = exc.reason
                    return stats
                continue
        else:
            facts, usage = result
            _log_call(conn, extractor, run_id, pid, now, "extract_batch", "ok", usage)
            error = None
        _save(conn, extractor, pid, facts, error, now, stats)
    return stats


def _save(
    conn: sqlite3.Connection,
    extractor: FactExtractor,
    posting_id: int,
    facts: Facts | None,
    error: str | None,
    now: Callable[[], datetime],
    stats: ExtractStats,
) -> None:
    save_extraction(
        conn,
        posting_id,
        model=extractor.model,
        prompt_version=extractor.prompt_version,
        facts=facts,
        error=error,
        created_at=now(),
    )
    conn.commit()
    if facts is None:
        stats.failed += 1
    else:
        stats.extracted += 1


def _log_call(
    conn: sqlite3.Connection,
    extractor: FactExtractor,
    run_id: int | None,
    posting_id: int | None,
    now: Callable[[], datetime],
    purpose: str,
    outcome: str,
    usage: Usage,
    error: str | None = None,
) -> None:
    log_ai_call(
        conn,
        run_id=run_id,
        posting_id=posting_id,
        purpose=purpose,
        model=extractor.model,
        prompt_version=extractor.prompt_version,
        outcome=outcome,
        usage=usage,
        at=now(),
        error=error,
    )
    # Commit at once: an invalid answer is retried next, and holding the write lock
    # through that API call would block the web app for seconds.
    conn.commit()


def ad_input(row: sqlite3.Row | Mapping[str, Any]) -> AdInput:
    """The extractor's input from a pending_extractions row: text plus page data."""
    page = json.loads(row["structured"] or "{}")
    region = page.get("addressRegion")
    location = page.get("addressLocality")
    if location and region:
        location = f"{location} ({region})"
    lines = (
        ("Location", location),
        ("Card location", row["location"]),
        ("Experience", page.get("experienceRequirements") or row["experience"]),
        ("Card requirements", " · ".join(json.loads(row["requirements"]))),
        ("Education", page.get("educationRequirements")),
        ("Category", page.get("occupationalCategory")),
        # Seen live: ", Alkalmazotti jogviszony".
        ("Employment", (page.get("employmentType") or "").strip(" ,")),
    )
    return AdInput(
        title=row["title"],
        text=row["text"],
        page=tuple((label, value) for label, value in lines if value),
    )


def _extract_one(
    extractor: FactExtractor,
    row: sqlite3.Row,
    log_call: Callable[[str, Usage], None],
    *,
    attempts: int = EXTRACT_ATTEMPTS,
    reason: str = "",
) -> tuple[Facts | None, str | None]:
    """(facts, None) on success, (None, reason) after `attempts` invalid answers.

    reason: why an earlier try (a batch answer) was invalid, kept if no try is left.
    """
    for _ in range(attempts):
        try:
            facts, usage = extractor.extract(ad_input(row))
        except ExtractionInvalid as exc:
            log_call("invalid", exc.usage)
            reason = exc.reason
            continue
        log_call("ok", usage)
        return facts, None
    return None, reason


@dataclass
class EnrichReport:
    details: DetailStats
    extraction: ExtractStats | None
    problems: list[Problem]
    status: str  # the run's status after this step
    translation: TranslateStats | None = None  # None: the API writes the words


def run_enrich(
    conn: sqlite3.Connection,
    run_id: int,
    sources: Mapping[str, DetailSource],
    extractor: FactExtractor | None,
    *,
    now: Callable[[], datetime],
    since: date,
    max_details: int,
    skip_sources: Collection[str] = (),
    pref_sets: Sequence[Sequence[Preference]] = (),
    batch: bool = False,
    reread: bool = False,
    translate: Ask | None = None,
) -> EnrichReport:
    """translate: adds the English words after the reading (None: the reading did)."""
    # First, so a duplicate is never fetched or read by the AI.
    marked = mark_duplicates(conn, today=now().date())
    conn.commit()
    if marked:
        log.info("marked %d reposts and cross-source pairs as duplicates", marked)
    details = fetch_details(
        conn,
        sources,
        now=now,
        since=since,
        limit=max_details,
        skip_sources=skip_sources,
        pref_sets=pref_sets,
    )
    details.from_feed = details_from_feeds(
        conn, now=now, since=since, pref_sets=pref_sets
    )
    details.from_alert = details_from_alerts(
        conn, sources, now=now, since=since, pref_sets=pref_sets
    )
    extraction = None
    if extractor is not None:
        extraction = extract_pending(
            conn,
            extractor,
            run_id=run_id,
            now=now,
            limit=max_details,
            batch=batch,
            reread=reread,
        )
    translation = None
    if translate is not None:
        translation = translate_pending(conn, translate, limit=max_details)
    problems = evaluate_enrich(
        details,
        extraction,
        ai_enabled=extractor is not None,
        translation=translation,
    )
    status = record_enrich(
        conn,
        run_id,
        finished_at=now(),
        ads_fetched=details.fetched,
        ads_failed=details.failed,
        facts_extracted=extraction.extracted if extraction else 0,
        facts_failed=extraction.failed if extraction else 0,
        problems=problems,
    )
    return EnrichReport(details, extraction, problems, status, translation)
