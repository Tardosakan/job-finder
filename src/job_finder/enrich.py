"""After collection: read each new posting's full ad (and, later, its AI facts)."""

import logging
import sqlite3
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from job_finder.db.details import (
    mark_closed,
    pending_details,
    save_detail,
    save_detail_failure,
)
from job_finder.sources.base import AdGone, DetailSource, SourceBlocked

log = logging.getLogger(__name__)


@dataclass
class DetailStats:
    fetched: int = 0
    failed: int = 0
    closed: int = 0
    skipped_card: int = 0
    blocked: dict[str, int] = field(default_factory=dict)


def fetch_details(
    conn: sqlite3.Connection,
    sources: Mapping[str, DetailSource],
    *,
    now: Callable[[], datetime],
    since: date,
    limit: int,
    skip_sources: Collection[str] = (),
) -> DetailStats:
    stats = DetailStats()
    for posting in pending_details(conn, since=since, limit=limit):
        source = sources.get(posting["source"])
        if (
            source is None
            or source.name in skip_sources
            or source.name in stats.blocked
        ):
            continue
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
