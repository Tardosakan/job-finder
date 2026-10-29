"""profession.hu application confirmations -> (title, company) (fixture: applied.eml)."""

import email
from email import policy
from pathlib import Path

import pytest

from job_finder.sources.profession_alert import ALERT_PARSER
from job_finder.sources.profession_applied import APPLY_PARSER, parse_confirmation
from job_finder.sources.registry import alert_parsers, apply_parsers

FIXTURE = Path(__file__).parent / "fixtures" / "alerts" / "applied.eml"


def _subject_and_html() -> tuple[str, str]:
    message = email.message_from_bytes(FIXTURE.read_bytes(), policy=policy.default)
    body = message.get_body(("html",))
    assert body is not None
    return str(message["Subject"]), body.get_content()


def test_reads_title_and_company() -> None:
    assert parse_confirmation(*_subject_and_html()) == (
        "Teszt ügyfélszolgálati munkatárs",
        "Példa Informatika Zrt.",
    )


def test_other_subject_is_not_mine() -> None:
    assert parse_confirmation("Elfelejtett jelszó", _subject_and_html()[1]) is None


def test_company_row_missing_raises() -> None:
    subject, _ = _subject_and_html()
    with pytest.raises(ValueError):
        parse_confirmation(subject, "<p>x</p>")


def test_registered() -> None:
    assert APPLY_PARSER in apply_parsers()
    assert APPLY_PARSER.senders == {"noreply@profession.hu"}
    assert APPLY_PARSER.dkim_domain == "profession.hu"
    assert alert_parsers() == [ALERT_PARSER]
