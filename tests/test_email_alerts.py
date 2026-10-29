"""The IMAP email-alert adapter, against a fake mailbox (no network)."""

import imaplib
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import ClassVar

import pytest

from job_finder.sources import email_alerts
from job_finder.sources.base import Application, Collector, SearchOutcome
from job_finder.sources.email_alerts import EmailAlerts, ImapMailbox
from job_finder.sources.profession_alert import ALERT_PARSER
from job_finder.sources.profession_applied import APPLY_PARSER
from job_finder.sources.registry import SourceConfigError, available

FIXTURES = Path(__file__).parent / "fixtures" / "alerts"
TODAY = date(2026, 10, 20)
DONE = "job-finder/done"


def _mail(
    fixture: str = "search_alert.eml",
    *,
    sender: str | None = None,
    auth: list[str] | None = None,
    sent: str | None = None,
    body: str | None = None,
) -> bytes:
    text = (FIXTURES / fixture).read_text(encoding="utf-8")
    head, html = text.split("\n\n", 1)
    if sender is not None:
        head = re.sub(r"^From: .*$", f"From: {sender}", head, flags=re.MULTILINE)
    if sent is not None:
        head = re.sub(r"^Date: .*$", f"Date: {sent}", head, flags=re.MULTILINE)
    if auth is not None:
        head = re.sub(r"^Authentication-Results: .*\n", "", head, flags=re.MULTILINE)
        head = "".join(f"Authentication-Results: {a}\n" for a in auth) + head
    return f"{head}\n\n{body if body is not None else html}".encode()


def _sent_on(raw: bytes) -> date:
    found = re.search(rb"^Date: (.*)$", raw, re.MULTILINE)
    assert found is not None
    return parsedate_to_datetime(found.group(1).decode()).date()


class FakeMailbox:
    def __init__(
        self,
        folders: dict[str, list[bytes]],
        *,
        fail_fetch: frozenset[str] = frozenset(),
        fail_move: bool = False,
        strict: bool = False,  # like Gmail: an unknown folder can't be selected
    ) -> None:
        self.folders = {
            name: dict(enumerate(mails, 1)) for name, mails in folders.items()
        }
        if not strict:
            self.folders.setdefault(DONE, {})
        self.fail_fetch = fail_fetch
        self.fail_move = fail_move
        self.selected = ""
        self.searched: list[tuple[str, date]] = []
        self.moved: list[str] = []
        self.closed = False

    def uids(self, folder: str, since: date) -> list[str]:
        if folder not in self.folders:
            raise imaplib.IMAP4.error("IMAP NO: [NONEXISTENT] Unknown Mailbox")
        self.selected = folder
        self.searched.append((folder, since))
        return [  # IMAP SINCE: by date received (here: the Date header)
            str(uid)
            for uid, raw in self.folders.get(folder, {}).items()
            if _sent_on(raw) >= since
        ]

    def fetch(self, uid: str) -> bytes:
        if uid in self.fail_fetch:
            raise imaplib.IMAP4.abort("socket error: EOF")
        return self.folders[self.selected][int(uid)]

    def move(self, uid: str, folder: str) -> None:
        if self.fail_move:
            raise imaplib.IMAP4.error("IMAP NO: [OVERQUOTA] quota exceeded")
        self.folders.setdefault(folder, {})
        self.moved.append(uid)
        self.folders[folder][int(uid)] = self.folders[self.selected].pop(int(uid))

    def close(self) -> None:
        self.closed = True


def _adapter(mailbox: FakeMailbox, **kwargs) -> EmailAlerts:
    return EmailAlerts(
        lambda: mailbox,
        [ALERT_PARSER],
        apply=[APPLY_PARSER],
        today=lambda: TODAY,
        **kwargs,
    )


def test_email_adapter_is_registered() -> None:
    spec = available()["email"]
    assert spec.display_name == "email alerts"
    assert (spec.terms.status, spec.terms.forbidden) == ("own inbox", False)
    assert spec.settings == frozenset(
        {"host", "user", "folder", "done_folder", "max_age_days", "quiet_days"}
    )


def test_it_is_a_collector_without_searches() -> None:
    adapter = _adapter(FakeMailbox({}))
    assert isinstance(adapter, Collector)
    assert adapter.searched is False


def test_each_email_becomes_one_outcome_and_is_moved_after_the_next_pull() -> None:
    mailbox = FakeMailbox({"INBOX": [_mail(), _mail("top5.eml")]})
    outcomes = _adapter(mailbox).collect([])
    first = next(outcomes)
    assert first.source == "email"
    assert first.keyword == "4 új állás IT support, Helpdesk · 10-17 22:59"
    assert (first.pages_fetched, first.parse_errors, first.error) == (1, 0, None)
    assert [c.source_id for c in first.cards][:2] == ["3100001", "3100002"]
    assert mailbox.moved == []  # not before the pipeline stored the cards
    second = next(outcomes)
    assert mailbox.moved == ["1"]
    assert second.keyword == "TOP 5 állás neked válogatva · 10-19 10:54"
    assert list(outcomes) == []
    assert mailbox.moved == ["1", "2"]
    assert mailbox.closed


def test_email_without_jobs_is_not_moved() -> None:
    mailbox = FakeMailbox({"INBOX": [_mail(body="<html><p>Kedves Teszt!</p></html>")]})
    outcomes = list(_adapter(mailbox).collect([]))
    assert len(outcomes) == 1 and outcomes[0].cards == []
    assert mailbox.moved == []  # re-read after the parser is fixed


GOOD_AUTH = "mx.google.com; dkim=pass header.i=@profession.hu header.s=default"


@pytest.mark.parametrize(
    "mail",
    [
        _mail(auth=["mx.google.com; dkim=fail header.i=@profession.hu"]),
        _mail(auth=["mx.google.com; dkim=pass header.i=@example.com"]),
        _mail(auth=["mx.google.com; dkim=pass header.i=@notprofession.hu"]),
        # A forged result lower down: only the top one is the alerts account's own.
        _mail(auth=["mx.google.com; dkim=none", GOOD_AUTH]),
        _mail(auth=["evil.example; dkim=pass header.i=@profession.hu"]),
        _mail(auth=[]),
    ],
    ids=[
        "dkim-fail",
        "other-domain",
        "lookalike",
        "forged-lower",
        "other-server",
        "none",
    ],
)
def test_unverified_email_stays_in_inbox_with_one_warning(mail: bytes) -> None:
    mailbox = FakeMailbox({"INBOX": [mail, mail]})
    outcomes = list(_adapter(mailbox).collect([]))
    assert mailbox.moved == []
    assert [o.keyword for o in outcomes] == ["inbox"]
    assert outcomes[0].cards == []
    assert outcomes[0].error is not None and "2 email(s)" in outcomes[0].error
    assert "allasertesito@profession.hu" in outcomes[0].error


def test_non_alert_senders_are_skipped_quietly() -> None:
    # The alerts account's own Google notices, an employer's reply: not alerts, and
    # nothing to fix, so no daily warning. They stay in the inbox, unread.
    others = [
        _mail(sender="Google <no-reply@accounts.google.com>"),
        _mail(sender="Profession.hu <info@profession.hu>"),
    ]
    mailbox = FakeMailbox({"INBOX": [*others, _mail("top5.eml")]})
    outcomes = list(_adapter(mailbox).collect([]))
    assert [o.keyword[:5] for o in outcomes] == ["TOP 5"]
    assert mailbox.moved == ["3"]


def test_confirmation_becomes_an_application_and_is_moved() -> None:
    mailbox = FakeMailbox({"INBOX": [_mail("applied.eml")]})
    outcomes = _adapter(mailbox, quiet_days=7).collect([])  # sent 4 days ago
    first = next(outcomes)
    assert first.cards == [] and first.error is None
    assert first.applications == (
        Application(
            "teszt@example.com",
            "Teszt ügyfélszolgálati munkatárs",
            "Példa Informatika Zrt.",
            datetime(2026, 10, 16, 18, 4, 30, tzinfo=timezone(timedelta(hours=2))),
        ),
    )
    assert mailbox.moved == []  # not before the pipeline marked it applied
    assert list(outcomes) == []
    assert mailbox.moved == ["1"]


def test_other_noreply_email_is_skipped_quietly() -> None:
    other = _mail("applied.eml").replace(
        b"Subject: Jelentkez\xc3\xa9s sikeresen", b"Subject: Elfelejtett jelsz\xc3\xb3"
    )
    assert other != _mail("applied.eml")
    mailbox = FakeMailbox({"INBOX": [other, _mail("top5.eml")]})
    outcomes = list(_adapter(mailbox).collect([]))
    assert [o.keyword[:5] for o in outcomes] == ["TOP 5"]
    assert mailbox.moved == ["2"]


def test_confirmation_failing_dkim_stays_with_a_warning() -> None:
    mail = _mail(
        "applied.eml", auth=["mx.google.com; dkim=fail header.i=@profession.hu"]
    )
    mailbox = FakeMailbox({"INBOX": [mail]})
    outcomes = list(_adapter(mailbox).collect([]))
    assert mailbox.moved == []
    assert [o.keyword for o in outcomes] == ["inbox"]
    assert outcomes[0].error is not None
    assert "noreply@profession.hu" in outcomes[0].error


def test_only_non_alert_emails_still_count_as_silence() -> None:
    mailbox = FakeMailbox(
        {"INBOX": [_mail(sender="Google <no-reply@accounts.google.com>")]}
    )
    outcomes = list(_adapter(mailbox, quiet_days=3).collect([]))
    assert [o.error for o in outcomes] == [
        "no alert email for 3 days - check the Gmail forward"
    ]


def test_unverified_note_survives_a_missing_done_label() -> None:
    # First deploy: nothing was moved yet, so Gmail has no job-finder/done label.
    mailbox = FakeMailbox({"INBOX": [_mail(auth=[])]}, strict=True)
    outcomes = list(_adapter(mailbox).collect([]))
    assert [o.keyword for o in outcomes] == ["inbox"]
    assert outcomes[0].error is not None
    assert "could not verify" in outcomes[0].error
    assert "no alert email for 3 days" in outcomes[0].error


def test_one_unreadable_email_does_not_block_the_others() -> None:
    mailbox = FakeMailbox(
        {"INBOX": [_mail(), _mail("top5.eml")]}, fail_fetch=frozenset({"1"})
    )
    outcomes = list(_adapter(mailbox).collect([]))
    assert outcomes[0].keyword == "email 1"
    assert outcomes[0].error is not None and "EOF" in outcomes[0].error
    assert outcomes[1].keyword.startswith("TOP 5")
    assert mailbox.moved == ["2"]


def test_a_failed_move_is_reported_and_reading_goes_on() -> None:
    mailbox = FakeMailbox({"INBOX": [_mail(), _mail("top5.eml")]}, fail_move=True)
    outcomes = list(_adapter(mailbox).collect([]))
    assert [o.keyword[:5] for o in outcomes] == ["4 új ", "TOP 5", "inbox"]
    assert outcomes[-1].error is not None
    assert "could not move 2 email(s)" in outcomes[-1].error


def test_dkim_of_a_subdomain_counts() -> None:
    mail = _mail(auth=["mx.google.com; dkim=pass header.i=@mail.profession.hu"])
    mailbox = FakeMailbox({"INBOX": [mail]})
    assert next(o.keyword for o in _adapter(mailbox).collect([])) != "inbox"


def test_login_failure_is_one_inbox_outcome() -> None:
    def refuse() -> FakeMailbox:
        raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")

    outcomes = list(
        EmailAlerts(refuse, [ALERT_PARSER], today=lambda: TODAY).collect([])
    )
    assert len(outcomes) == 1
    assert outcomes[0].keyword == "inbox"
    assert outcomes[0].error is not None
    assert "Invalid credentials" in outcomes[0].error


def test_silence_warns_after_quiet_days() -> None:
    old = _mail(sent="Wed, 14 Oct 2026 08:00:00 +0200")
    mailbox = FakeMailbox({"INBOX": [old]})
    outcomes = list(_adapter(mailbox, quiet_days=3).collect([]))
    silence = outcomes[-1]
    assert silence.keyword == "inbox"
    assert silence.error == "no alert email for 3 days - check the Gmail forward"
    assert (DONE, date(2026, 10, 17)) in mailbox.searched


def test_recent_done_email_keeps_it_quiet() -> None:
    mailbox = FakeMailbox({"INBOX": [], DONE: [_mail()]})
    assert list(_adapter(mailbox, quiet_days=3).collect([])) == []


def test_recent_inbox_email_keeps_it_quiet() -> None:
    mailbox = FakeMailbox({"INBOX": [_mail(sent="Mon, 19 Oct 2026 08:00:00 +0200")]})
    outcomes = list(_adapter(mailbox, quiet_days=3).collect([]))
    assert [o.keyword for o in outcomes] == [
        "4 új állás IT support, Helpdesk · 10-19 08:00"
    ]


def test_only_recent_emails_are_read() -> None:
    mailbox = FakeMailbox({"Alerts": []})
    list(_adapter(mailbox, max_age_days=7, folder="Alerts").collect([]))
    assert mailbox.searched[0] == ("Alerts", date(2026, 10, 13))


def test_ignores_searches() -> None:
    mailbox = FakeMailbox({"INBOX": [_mail()]})
    outcomes = list(_adapter(mailbox).collect([("helpdesk", 2)]))
    assert all(isinstance(o, SearchOutcome) for o in outcomes)
    assert "helpdesk" not in [o.keyword for o in outcomes]


def _build(
    settings: dict, monkeypatch: pytest.MonkeyPatch, password: str | None = "pw"
):
    if password is None:
        monkeypatch.delenv("JOB_FINDER_IMAP_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("JOB_FINDER_IMAP_PASSWORD", password)
    return email_alerts.ADAPTER.build(None, settings)  # type: ignore[arg-type]


def test_missing_password_is_a_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SourceConfigError, match="JOB_FINDER_IMAP_PASSWORD"):
        _build({"user": "alerts@example.com"}, monkeypatch, password=None)


def test_missing_user_is_a_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SourceConfigError, match="user"):
        _build({}, monkeypatch)


def test_bad_setting_type_is_a_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SourceConfigError, match="quiet_days"):
        _build({"user": "a@example.com", "quiet_days": "3"}, monkeypatch)


def test_build_does_not_connect(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_network(*args, **kwargs):
        raise AssertionError("connected at build time")

    monkeypatch.setattr(imaplib, "IMAP4_SSL", no_network)
    adapter = _build({"user": "a@example.com", "quiet_days": 5}, monkeypatch)
    assert adapter.name == "email"


class FakeImap:
    """imaplib.IMAP4_SSL's answers, as Gmail gives them."""

    instances: ClassVar[list["FakeImap"]] = []

    def __init__(self, host: str, timeout: float | None = None) -> None:
        self.host = host
        self.calls: list[tuple] = []
        FakeImap.instances.append(self)

    def login(self, user: str, password: str):
        self.calls.append(("login", user, password))
        return "OK", [b"ok"]

    def select(self, mailbox: str, readonly: bool = False) -> tuple[str, list]:
        self.calls.append(("select", mailbox, readonly))
        return "OK", [b"2"]

    def create(self, mailbox: str):
        self.calls.append(("create", mailbox))
        return "NO", [b"[ALREADYEXISTS] Duplicate folder name"]

    def uid(self, command: str, *args) -> tuple[str, list]:
        self.calls.append(("uid", command, *args))
        if command == "SEARCH":
            return "OK", [b"7 9"]
        if command == "FETCH":
            return "OK", [(b"7 (UID 7 BODY[] {3}", b"raw"), b")"]
        return "OK", [b"done"]

    def logout(self):
        self.calls.append(("logout",))
        return "BYE", [b""]


def test_imap_mailbox_speaks_gmail(monkeypatch: pytest.MonkeyPatch) -> None:
    import locale

    FakeImap.instances.clear()
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeImap)
    try:  # month names must not follow the locale ("okt." would break SEARCH)
        locale.setlocale(locale.LC_TIME, "hu_HU.UTF-8")
    except locale.Error:
        pass
    try:
        box = ImapMailbox("imap.gmail.com", "alerts@example.com", "pw")
        assert box.uids("INBOX", date(2026, 10, 13)) == ["7", "9"]
        assert box.fetch("7") == b"raw"
        box.move("7", DONE)
        box.move("9", DONE)
        box.close()
    finally:
        locale.setlocale(locale.LC_TIME, "C")
    calls = FakeImap.instances[0].calls
    assert ("login", "alerts@example.com", "pw") in calls
    assert ("select", '"INBOX"', False) in calls
    assert ("uid", "SEARCH", "SINCE", "13-Oct-2026") in calls
    assert ("uid", "FETCH", "7", "(BODY.PEEK[])") in calls
    assert calls.count(("create", f'"{DONE}"')) == 1  # once per session
    assert ("uid", "MOVE", "7", f'"{DONE}"') in calls
    assert calls[-1] == ("logout",)


def test_imap_mailbox_missing_folder_has_no_emails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class NoLabel(FakeImap):
        def select(self, mailbox: str, readonly: bool = False) -> tuple[str, list]:
            return "NO", [b"[NONEXISTENT] Unknown Mailbox: job-finder/done"]

    monkeypatch.setattr(imaplib, "IMAP4_SSL", NoLabel)
    box = ImapMailbox("imap.gmail.com", "a@example.com", "pw")
    assert box.uids(DONE, date(2026, 10, 17)) == []


def test_imap_mailbox_raises_on_a_failed_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Refusing(FakeImap):
        def uid(self, command: str, *args) -> tuple[str, list]:
            return "NO", [b"[CANNOT] nope"]

    monkeypatch.setattr(imaplib, "IMAP4_SSL", Refusing)
    box = ImapMailbox("imap.gmail.com", "a@example.com", "pw")
    with pytest.raises(imaplib.IMAP4.error, match="nope"):
        box.move("7", DONE)


def test_example_file_shows_the_email_table_switched_off() -> None:
    import tomllib

    example = Path(__file__).parents[1] / "sources.example.toml"
    table = tomllib.loads(example.read_text(encoding="utf-8"))["sources"]["email"]
    assert table["enabled"] is False
    assert set(table) - {"enabled"} <= email_alerts.ADAPTER.settings
    assert table["user"].endswith("@example.com")  # the real address only on the Asus
