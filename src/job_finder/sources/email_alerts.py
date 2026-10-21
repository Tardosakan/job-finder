"""Job-alert emails from an alerts-only mailbox, over IMAP.

The sites' own alert emails, forwarded to a mailbox that holds nothing else: the service
used as intended. Each email is read by the parser that claims its sender (a module-level
ALERT_PARSER, found like adapters are), then moved to a "done" label once its jobs are
stored. Moving an email back to the inbox makes the next run read it again.
"""

import email
import imaplib
import logging
import os
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import date, datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Protocol

from job_finder.http import PoliteFetcher
from job_finder.sources.base import AlertParser, SearchOutcome, Terms
from job_finder.sources.registry import AdapterSpec, SourceConfigError, alert_parsers

log = logging.getLogger(__name__)

SOURCE_NAME = "email"
TERMS = Terms(status="own inbox", forbidden=False)
PASSWORD_ENV = "JOB_FINDER_IMAP_PASSWORD"
INBOX_KEYWORD = "inbox"  # the outcome for the mailbox itself: login, silence, rejects
# The alerts account's own Gmail writes the topmost Authentication-Results header.
_AUTH_SERVER = "mx.google.com"
_DKIM_PASS = re.compile(r"\bdkim=pass\b[^;]*?\bheader\.[id]=@?([\w.-]+)", re.IGNORECASE)
# IMAP dates use English month names, whatever the locale.
_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


class Mailbox(Protocol):
    def uids(self, folder: str, since: date) -> list[str]:
        """Select `folder`; the ids of its emails received on or after `since`."""
        ...

    def fetch(self, uid: str) -> bytes:
        """The whole email from the selected folder, without marking it read."""
        ...

    def move(self, uid: str, folder: str) -> None: ...

    def close(self) -> None: ...


class EmailAlerts:
    name = SOURCE_NAME
    searched = False  # runs once per collect, without saved searches

    def __init__(
        self,
        mailbox_factory: Callable[[], Mailbox],
        parsers: Sequence[AlertParser],
        *,
        folder: str = "INBOX",
        done_folder: str = "job-finder/done",
        max_age_days: int = 7,
        quiet_days: int = 3,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._open = mailbox_factory
        self._parsers = {sender: p for p in parsers for sender in p.senders}
        self._folder = folder
        self._done = done_folder
        self._max_age = timedelta(days=max_age_days)
        self._quiet_days = quiet_days
        self._today = today

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        try:
            mailbox = self._open()
        except Exception as exc:
            # A wrong password or no network must not cost the other adapters.
            log.warning("cannot open the alerts mailbox: %s", exc, exc_info=True)
            yield self._inbox_outcome(
                [f"cannot open the mailbox: {type(exc).__name__}: {exc}"]
            )
            return
        try:
            yield from self._read(mailbox)
        finally:
            mailbox.close()

    def _read(self, mailbox: Mailbox) -> Iterator[SearchOutcome]:
        today = self._today()
        quiet_since = today - timedelta(days=self._quiet_days)
        heard_lately = False
        rejected: list[str] = []
        for uid in mailbox.uids(self._folder, today - self._max_age):
            message = email.message_from_bytes(
                mailbox.fetch(uid), policy=policy.default
            )
            assert isinstance(message, EmailMessage)
            sender = parseaddr(str(message.get("From", "")))[1].lower()
            parser = self._parsers.get(sender)
            if parser is None or not _dkim_passed(message, parser.dkim_domain):
                rejected.append(sender or "?")
                continue
            sent = _sent_at(message)
            heard_lately = heard_lately or sent.date() >= quiet_since
            outcome = _outcome(message, parser, sent)
            yield outcome
            # Resumed only after the pipeline stored this outcome's cards.
            if outcome.cards:
                mailbox.move(uid, self._done)
        notes = []
        if rejected:
            notes.append(
                f"left {len(rejected)} email(s) in the inbox that no alert parser"
                f" could verify (sender or DKIM): {', '.join(sorted(set(rejected)))}"
            )
        if not heard_lately and not mailbox.uids(self._done, quiet_since):
            notes.append(
                f"no alert email for {self._quiet_days} days - check the Gmail forward"
            )
        if notes:
            yield self._inbox_outcome(notes)

    def _inbox_outcome(self, notes: list[str]) -> SearchOutcome:
        return SearchOutcome(self.name, INBOX_KEYWORD, 0, [], 0, error="; ".join(notes))


def _dkim_passed(message: EmailMessage, domain: str) -> bool:
    """The topmost result (the receiving Gmail's own) passed DKIM for `domain`."""
    results = message.get_all("Authentication-Results") or []
    if not results:
        return False
    top = str(results[0])
    if top.split(";", 1)[0].strip().lower() != _AUTH_SERVER:
        return False
    return any(
        d == domain or d.endswith("." + domain)
        for d in (m.group(1).lower() for m in _DKIM_PASS.finditer(top))
    )


def _sent_at(message: EmailMessage) -> datetime:
    try:
        return parsedate_to_datetime(str(message["Date"]))
    except (TypeError, ValueError):
        return datetime.now().astimezone()


def _outcome(
    message: EmailMessage, parser: AlertParser, sent: datetime
) -> SearchOutcome:
    keyword = f"{message.get('Subject', '')} · {sent:%m-%d %H:%M}"
    body = message.get_body(("html",))
    if body is None:
        return SearchOutcome(SOURCE_NAME, keyword, 1, [], 0, error="no HTML part")
    parsed = parser.parse(str(body.get_content()), sent.date())
    return SearchOutcome(
        SOURCE_NAME, keyword, 1, parsed.cards, len(parsed.parse_errors)
    )


class ImapMailbox:
    """Mailbox over IMAP (Gmail: imap.gmail.com, an app password)."""

    def __init__(
        self, host: str, user: str, password: str, *, timeout: float = 60
    ) -> None:
        self._imap = imaplib.IMAP4_SSL(host, timeout=timeout)
        self._imap.login(user, password)
        self._created: set[str] = set()

    def uids(self, folder: str, since: date) -> list[str]:
        _ok(self._imap.select(_quote(folder), readonly=False))
        day = f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}"
        data = _ok(self._imap.uid("SEARCH", "SINCE", day))
        return data[0].decode().split() if data and data[0] else []

    def fetch(self, uid: str) -> bytes:
        data = _ok(self._imap.uid("FETCH", uid, "(BODY.PEEK[])"))
        for part in data:
            if isinstance(part, tuple):
                return part[1]
        raise imaplib.IMAP4.error(f"no body for email {uid}")

    def move(self, uid: str, folder: str) -> None:
        if folder not in self._created:
            self._imap.create(_quote(folder))  # "NO [ALREADYEXISTS]" is fine
            self._created.add(folder)
        _ok(self._imap.uid("MOVE", uid, _quote(folder)))

    def close(self) -> None:
        try:
            self._imap.logout()
        except (imaplib.IMAP4.error, OSError):
            pass


def _ok(answer: tuple[str, list[Any]]) -> list[Any]:
    status, data = answer
    if status != "OK":
        detail = b" ".join(d for d in data if isinstance(d, bytes)).decode(
            errors="replace"
        )
        raise imaplib.IMAP4.error(f"IMAP {status}: {detail}")
    return data


def _quote(folder: str) -> str:
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


_SETTING_TYPES: dict[str, type] = {
    "host": str,
    "user": str,
    "folder": str,
    "done_folder": str,
    "max_age_days": int,
    "quiet_days": int,
}


def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> EmailAlerts:
    for key, value in settings.items():
        kind = _SETTING_TYPES[key]
        if not isinstance(value, kind) or isinstance(value, bool):
            raise SourceConfigError(
                f"sources.{SOURCE_NAME}.{key} must be a {kind.__name__}"
            )
    user = settings.get("user")
    if not user:
        raise SourceConfigError(f'sources.{SOURCE_NAME} needs user = "<address>"')
    password = os.environ.get(PASSWORD_ENV)
    if not password:
        raise SourceConfigError(
            f"sources.{SOURCE_NAME} is on but {PASSWORD_ENV} is not set (put the app"
            " password in .env, never in sources.toml)"
        )
    host = settings.get("host", "imap.gmail.com")
    return EmailAlerts(
        lambda: ImapMailbox(host, user, password),
        alert_parsers(),
        **{
            k: settings[k]
            for k in ("folder", "done_folder", "max_age_days", "quiet_days")
            if k in settings
        },
    )


ADAPTER = AdapterSpec(
    name=SOURCE_NAME,
    display_name="email alerts",
    terms=TERMS,
    build=_build,
    settings=frozenset(_SETTING_TYPES),
)
