"""Application confirmation emails -> the liked job marked applied.

The email names the job by title and company only, so it counts when exactly one of
the profile's likes has both and that one is not applied yet: with a repost liked twice
and one of them marked by hand, the email cannot tell which, so it marks nothing. It
then does what "Mark applied" does: the applied date (the email's) and the CV kept as
sent, its PDF dropped.
"""

import logging
import sqlite3
from collections.abc import Mapping, Sequence

from job_finder.db.accounts import account_by_name
from job_finder.db.decisions import all_likes, mark_applied
from job_finder.db.tailored import send
from job_finder.sources.base import Application

log = logging.getLogger(__name__)


def same_name(a: str, b: str | None) -> bool:
    """Whether two job titles (or two company names) are the same name.

    True when both are equal after lower-casing, turning every run of whitespace (a
    non-breaking space too) into one space, and trimming the ends. Accents count:
    "Ugyfelszolgalati" is not "Ügyfélszolgálati". `b` is None (a posting without a
    company) -> False.
    """
    if b is None:
        return False
    return " ".join(a.lower().split()) == " ".join(b.lower().split())


def record_applications(
    conn: sqlite3.Connection,
    applications: Sequence[Application],
    owners: Mapping[str, str],
) -> int:
    """Mark each application's liked job applied; the number marked. Does not commit.

    `owners`: email address (lower case) -> profile name. An unknown address, no match,
    two matches or an already applied match leave everything as it was (a log line
    says why).
    """
    marked = 0
    for application in applications:
        name = owners.get(application.to)
        account = account_by_name(conn, name) if name else None
        if account is None:
            log.info("confirmation for %s: no profile has this email", application.to)
            continue
        matches = [
            (decision_id, applied)
            for decision_id, title, company, applied in all_likes(conn, account.id)
            if same_name(application.title, title)
            and same_name(application.company, company)
        ]
        if len(matches) != 1 or matches[0][1]:
            log.info(
                "confirmation %r at %r: %d likes match (%d applied), none marked",
                application.title,
                application.company,
                len(matches),
                sum(applied for _, applied in matches),
            )
            continue
        decision_id = matches[0][0]
        mark_applied(conn, account.id, decision_id, at=application.sent_at, by="email")
        send(conn, account.id, decision_id, at=application.sent_at)
        log.info("marked decision %d applied from its confirmation", decision_id)
        marked += 1
    return marked
