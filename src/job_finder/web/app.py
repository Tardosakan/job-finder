"""The phone app: the ranked feed, behind the Tailscale login check.

Reads ranked jobs and (from slice 2) records decisions, nothing else: it never
collects, enriches or calls the AI, so nothing done from the phone can cost money.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import RequestResponseEndpoint

from job_finder.config import Settings
from job_finder.db.connection import connect
from job_finder.db.preferences import list_preferences
from job_finder.db.runs import recent_runs
from job_finder.db.searches import default_profile_id
from job_finder.rank.feed import FeedResult, ranked_jobs

FEED_CARDS = 30
LOGIN_HEADER = "Tailscale-User-Login"
_HERE = Path(__file__).parent


def create_app(settings: Settings) -> FastAPI:
    if not settings.allowed_tailscale_login:
        raise ValueError("ALLOWED_TAILSCALE_LOGIN is not set")
    allowed = settings.allowed_tailscale_login.strip().casefold()
    templates = Jinja2Templates(directory=_HERE / "templates")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_the_user(request: Request, call_next: RequestResponseEndpoint):
        # Trusted only because the app listens on loopback, behind `tailscale serve`.
        login = request.headers.get(LOGIN_HEADER, "").strip().casefold()
        if login != allowed:
            return PlainTextResponse("Not allowed", status_code=403)
        return await call_next(request)

    @contextmanager
    def reading() -> Iterator[sqlite3.Connection]:
        # One connection per request, in the handler's own thread (sqlite3 is
        # per-thread); query_only makes a GET unable to write even by mistake.
        conn = connect(settings.db_path)
        try:
            conn.execute("PRAGMA query_only = ON")
            yield conn
        finally:
            conn.close()

    def feed_now(conn: sqlite3.Connection) -> FeedResult | None:
        profile_id = default_profile_id(conn)
        if profile_id is None:
            return None
        prefs = list_preferences(conn, profile_id, enabled_only=True)
        return ranked_jobs(conn, profile_id, prefs, now=datetime.now().astimezone())

    def page(request: Request, name: str, conn: sqlite3.Connection, **context):
        return templates.TemplateResponse(
            request, name, {"tab": name, "last_run": _last_run(conn), **context}
        )

    @app.get("/", response_class=HTMLResponse)
    def feed(request: Request) -> Response:
        with reading() as conn:
            result = feed_now(conn)
            return page(
                request,
                "feed.html",
                conn,
                result=result,
                cards=result.visible[:FEED_CARDS] if result else [],
            )

    @app.get("/saved", response_class=HTMLResponse)
    def saved(request: Request) -> Response:
        with reading() as conn:
            return page(request, "saved.html", conn)

    @app.get("/hidden", response_class=HTMLResponse)
    def hidden(request: Request) -> Response:
        with reading() as conn:
            return page(request, "hidden.html", conn)

    app.mount("/static", StaticFiles(directory=_HERE / "static"), name="static")
    return app


def _last_run(conn: sqlite3.Connection) -> dict | None:
    """The header line: a failed run must not look like a quiet day."""
    runs = recent_runs(conn, limit=1)
    if not runs:
        return None
    run = runs[0]
    return {
        "started": datetime.fromisoformat(run["started_at"]).strftime("%Y-%m-%d %H:%M"),
        "status": run["status"],
        "problems": [p["message"] for p in json.loads(run["problems"])],
    }
