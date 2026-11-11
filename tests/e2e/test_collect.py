"""End to end: the daily collect, from a job-alert email to ranked jobs.

The real CLI runs (`init`, `collect`, `ranked`) on a fresh database. Only the mailbox is a
stand-in: it serves the committed, anonymised alert email instead of logging in to Gmail,
and the ads are not read by the AI (`--no-enrich`), so nothing leaves the machine.
"""

from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path

import pytest
from test_email_alerts import FIXTURES, TODAY, FakeMailbox, _adapter
from test_web import web_settings

from job_finder import cli
from job_finder.sources.profession_alert import ALERT_PARSER


def alert_titles(raw: bytes) -> list[str]:
    """The job titles the alert parser reads from the email: what collect must store."""
    message = message_from_bytes(raw, policy=policy.default)
    assert isinstance(message, EmailMessage)
    body = message.get_body(("html",))
    assert body is not None
    return [card.title for card in ALERT_PARSER.parse(body.get_content(), TODAY).cards]


def test_alert_email_becomes_ranked_jobs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    settings = web_settings(tmp_path / "jobs.db")
    raw = (FIXTURES / "search_alert.eml").read_bytes()
    titles = alert_titles(raw)
    assert titles, "the fixture must hold jobs"
    sources = {"email": _adapter(FakeMailbox({"INBOX": [raw]}))}

    assert cli.main(["init"], settings=settings) == 0
    assert cli.main(["collect", "--no-enrich"], settings=settings, sources=sources) == 0
    assert f"New jobs: {len(titles)}," in capsys.readouterr().out

    assert cli.main(["ranked", "--limit", "100"], settings=settings) == 0
    ranked = capsys.readouterr().out
    for title in titles:
        assert title in ranked

    # The next morning the same email is in the done folder: nothing new, nothing twice.
    assert cli.main(["collect", "--no-enrich"], settings=settings, sources=sources) == 0
    assert "New jobs: 0," in capsys.readouterr().out
