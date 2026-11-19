"""The real web server, and a phone-sized browser on it, for the browser tests."""

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Browser, Page, Playwright
from test_web import LOGIN, make_db

# Made-up jobs. The test account's preferences (test_web.PREFS) hide "senior" and boost
# "linux", so the feed shows "Linux rendszergazda" first and never the senior job.
TITLES = ("Rendszergazda", "Linux rendszergazda", "Senior Linux mérnök")
START_LIMIT_S = 15.0


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def server_env(tmp: Path) -> dict[str, str]:
    """Only what the server needs. Set (even empty) keys win over a `.env` file, so the
    author's real secrets and live database can never reach a test server."""
    keep = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
    return {
        **keep,
        "JOB_FINDER_DB": str(tmp / "jobs.db"),
        "JOB_FINDER_LOG_DIR": str(tmp / "logs"),
        "JOB_FINDER_SOURCES": str(tmp / "sources.toml"),
        "JOB_FINDER_BACKUP_DIR": str(tmp / "backups"),
        "ANTHROPIC_API_KEY": "",
        "DISCORD_WEBHOOK_URL": "",
    }


@pytest.fixture
def server(tmp_path: Path) -> Iterator[str]:
    """`job-finder web` on a free loopback port over a fresh made-up database."""
    make_db(tmp_path / "jobs.db", *TITLES)
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    # A file, not a pipe: nobody reads a pipe while the tests run, and a full one
    # (~800 requests of access log) would block the server.
    log_path = tmp_path / "server.log"
    log = log_path.open("wb")
    process = subprocess.Popen(
        [sys.executable, "-c", "import job_finder; job_finder.main()"]
        + ["web", "--port", str(port)],
        # `python -c` has no script file, so load_dotenv() looks for .env from the cwd:
        # the empty temp folder. (With `-m` or the `job-finder` script it would look up
        # from config.py and find the repo's .env; server_env's empty keys still win.)
        cwd=tmp_path,
        env=server_env(tmp_path),
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        deadline = time.monotonic() + START_LIMIT_S
        while True:
            if process.poll() is not None:
                output = log_path.read_text(errors="replace")
                pytest.fail(f"the server stopped at start:\n{output}")
            try:
                if httpx.get(url, headers={"Tailscale-User-Login": LOGIN}).is_success:
                    break
            except httpx.TransportError:
                pass  # not listening yet
            if time.monotonic() > deadline:
                pytest.fail(f"the server did not answer within {START_LIMIT_S:g} s")
            time.sleep(0.1)
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()  # a server stuck on stopping must not outlive the test
            process.wait()
        log.close()


IPHONE = "iPhone 13"


@pytest.fixture
def phone(
    browser: Browser, browser_name: str, playwright: Playwright, server: str
) -> Iterator[Page]:
    """A phone-sized page that logs in the way Tailscale does, on the card feed.

    In WebKit (`--browser webkit`) it is an iPhone (size, touch, Safari's user agent),
    the testers' phone; otherwise a typical Android phone in Chromium.
    """
    device = (
        dict(playwright.devices[IPHONE])
        if browser_name == "webkit"
        else {"viewport": {"width": 412, "height": 915}, "has_touch": True}
    )
    device.pop("default_browser_type", None)
    context = browser.new_context(
        **device,
        base_url=server,
        extra_http_headers={"Tailscale-User-Login": LOGIN},
        service_workers="block",  # always the live page, never one cached by sw.js
    )
    page = context.new_page()
    page.goto("/?view=cards")
    yield page
    context.close()
