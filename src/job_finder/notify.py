"""Optional Discord alert when a run is not healthy."""

import logging

import httpx

from job_finder.pipeline import RunReport

log = logging.getLogger(__name__)

DISCORD_LIMIT = 2000  # Discord rejects longer message content


def format_alert(report: RunReport) -> str:
    lines = [f"job-finder run #{report.run_id}: {report.status.upper()}"]
    lines += [f"- {p.message}" for p in report.problems]
    lines.append(
        f"New jobs: {report.new_postings}, already seen: {report.seen_postings}"
    )
    text = "\n".join(lines)
    if len(text) > DISCORD_LIMIT:
        text = text[: DISCORD_LIMIT - 1] + "…"
    return text


def send_discord(webhook_url: str, text: str, *, client: httpx.Client) -> bool:
    try:
        # The text can carry an ad's words or an error message: never let it ping
        # @everyone, a role or a user.
        payload = {"content": text, "allowed_mentions": {"parse": []}}
        response = client.post(webhook_url, json=payload)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        # Never log the webhook URL itself: it is a secret.
        log.warning("Discord alert failed: %s", type(exc).__name__)
        return False
    return True
