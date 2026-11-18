import json

import httpx

from job_finder.health import Problem
from job_finder.notify import DISCORD_LIMIT, format_alert, send_discord
from job_finder.pipeline import RunReport


def report(problems: list[Problem], status: str = "failed") -> RunReport:
    return RunReport(
        run_id=7,
        status=status,
        outcomes=[],
        new_postings=4,
        seen_postings=9,
        blocked={},
        problems=problems,
    )


def test_format_alert():
    text = format_alert(
        report([Problem("failed", "profession refused requests (HTTP 403).")])
    )
    assert text == (
        "job-finder run #7: FAILED\n"
        "- profession refused requests (HTTP 403).\n"
        "New jobs: 4, already seen: 9"
    )


def test_format_alert_truncates_to_discord_limit():
    text = format_alert(report([Problem("warning", "x" * 50)] * 200))
    assert len(text) == DISCORD_LIMIT
    assert text.endswith("…")


def test_send_discord_posts_content():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert send_discord("https://discord.example/hook", "hello", client=client) is True
    # No @everyone, role or user ping, whatever an ad title or error text says.
    assert json.loads(seen[0].content) == {
        "content": "hello",
        "allowed_mentions": {"parse": []},
    }


def test_send_discord_failure_does_not_raise():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert send_discord("https://discord.example/hook", "hello", client=client) is False


def test_send_discord_error_status_returns_false():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    assert send_discord("https://discord.example/hook", "hello", client=client) is False
