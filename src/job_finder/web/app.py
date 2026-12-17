"""The phone app: the ranked feed, behind the Tailscale login check.

Reads ranked jobs and records decisions, nothing else: it never collects, enriches
or calls the AI, so nothing done from the phone can cost money.
"""

import base64
import binascii
import dataclasses
import hashlib
import json
import sqlite3
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.types import Scope

from job_finder.apply import Route, queue_order
from job_finder.apply_values import Pay, SalaryMode, StartMode
from job_finder.config import Settings
from job_finder.cv.ad import MIN_AD_CHARS, cv_language
from job_finder.cv.paths import BadPath
from job_finder.cv.photo import PNG_MARK, photo_problem
from job_finder.cv.style import load_style
from job_finder.db.accounts import (
    APPLY_DETAIL_LIMIT,
    MAX_NOTICE_WEEKS,
    Account,
    account_for_login,
    apply_details,
    auto_approve,
    cv_after_like,
    has_photo,
    pay_period,
    photo_at,
    photo_of,
    set_apply_details,
    set_auto_approve,
    set_cv_after_like,
    set_language,
    set_pay_period,
    set_photo,
)
from job_finder.db.accounts import language as account_language
from job_finder.db.added import (
    MAX_PASTE_CHARS,
    add_job,
    read_again,
    reading_states,
    remove_added,
    set_heading,
)
from job_finder.db.briefs import brief_of
from job_finder.db.connection import connect
from job_finder.db.cv import (
    add_item,
    approve,
    approved_cv,
    edit_field,
    get_cv,
    remove_item,
    save_item,
)
from job_finder.db.decisions import (
    AlreadyDecided,
    NotALike,
    Swipe,
    add_decision,
    mark_applied,
    saved_jobs,
    set_apply_route,
    undo_last,
    unsave,
)
from job_finder.db.extractions import latest_facts, pay_facts
from job_finder.db.jobs import MAX_ACCOUNT_JOBS, picked_jobs, remove_job
from job_finder.db.jobs import add_job as pick_job
from job_finder.db.postings import postings_with_ad
from job_finder.db.preferences import (
    account_preferences,
    get_form,
    list_preferences,
    save_form,
    set_filter_state,
)
from job_finder.db.requests import (
    checkpoint_wal,
    drop_pdfs,
    latest_for_decisions,
    latest_request,
    open_request,
    open_request_for,
    queue_request,
    resend_mirrors,
)
from job_finder.db.runs import recent_runs
from job_finder.db.tailored import (
    StoredTailored,
    account_tailored,
    confirm,
    edit_tailored,
    get_tailored,
    remove_tailored_item,
    send,
    set_status,
    tailored_for_decision,
    tailored_pdf,
)
from job_finder.geo import Town, home_town
from job_finder.jobs import job_name, load_jobs
from job_finder.pay import PAY_PERIODS, PayPeriod
from job_finder.rank.feed import (
    RUN_GUARD,
    FeedJob,
    FeedResult,
    active_job,
    added_job,
    applied_job,
    ranked_jobs,
    runs_in_progress,
)
from job_finder.rank.filters import hide_counts
from job_finder.rank.fingerprint import prefs_fingerprint
from job_finder.rank.form import (
    MAX_HIDE_LENGTH,
    MAX_LANGUAGE_LENGTH,
    MAX_PLACE_LENGTH,
    STUDENT_WORDS,
    FormError,
    clean_form,
    form_with,
    language_label,
)
from job_finder.rank.prefs import Preference, PreferenceError
from job_finder.web.api import (
    AppliedOut,
    DecisionOut,
    FeedOut,
    FiltersOut,
    JobListItem,
    JobListOut,
    JobOut,
    JobPickIn,
    MyJobsOut,
    NextRunOut,
    PickedJobOut,
    RunOut,
    SavedOut,
    Sort,
    StatusOut,
    UndoneOut,
    applied_out,
    feed_out,
    filters_out,
    form_out,
    job_out,
    saved_out,
)
from job_finder.web.apply import (
    ApplyKitOut,
    RouteIn,
    kit_out,
    list_job_for,
    route_of,
    similar_pay,
    worked_out,
)
from job_finder.web.cv import (
    CV_LANGUAGE_COOKIE,
    LANGUAGES,
    MAX_PDF_BYTES,
    AddIn,
    CvOut,
    CvStateOut,
    CvViewOut,
    FieldIn,
    FieldsIn,
    ImportIn,
    ItemIn,
    PathIn,
    RequestOut,
    bad_value_text,
    cv_out,
    cv_sections,
    cv_shown,
    cv_state,
    draft_note,
    edit_target,
    me_line,
    request_out,
    section_flagged,
    section_line,
    shown_cv,
)
from job_finder.web.display import (
    FEED_LIST,
    SORT_LABELS,
    SORTS,
    AppliedInfo,
    FiltersView,
    applied_info,
    card_info,
    detail_info,
    filter_lines,
    list_rows,
    row_info,
    salary_summary,
    saved_groups,
    saved_row,
    saved_search_text,
    saved_title,
    with_distances,
)
from job_finder.web.strings import (
    Language,
    current_language,
    in_both,
    js_strings,
    t,
    t_html,
    t_in,
    tn_html,
    use_language,
)
from job_finder.web.tailored import (
    SavedCv,
    TailoredOut,
    TailoredStateOut,
    TailoredViewOut,
    check,
    fresh_pdf,
    pdf_filename,
    saved_cv,
    tailored_sections,
    tailored_stage,
    tailored_view,
)
from job_finder.web.tailored import (
    section_alert as tailored_alert,
)
from job_finder.web.tailored import (
    section_line as tailored_line,
)

FEED_CARDS = 30
KEEP_FOR_GOOD = "public, max-age=31536000, immutable"  # a year, never re-checked
# When the night run (timer 01:00) should have the new jobs ready: the empty Feed says
# "New jobs tomorrow by about 07:00".
JOBS_READY_AT = "07:00"
LOGIN_HEADER = "Tailscale-User-Login"
THEME_COOKIE = "jf_theme"  # set by prefs.js; read here, so the page never flashes
VIEW_COOKIE = "jf_view"  # the Feed's Cards | List, set the same way
VIEWS = ("cards", "list")  # the first is the default
# rank.form.FormError's keys -> their catalogue texts (the strings tests read these).
FORM_ERRORS = {
    "place": "filters.error.place",
    "language": "filters.error.language",
    "years": "filters.error.years",
    "title_words": "filters.error.title_words",
    "too_long": "filters.error.too_long",
}
# The browser's bar colour per theme: app.css's --surface.
THEME_COLORS = {"dark": "#101317", "light": "#f3f5f8"}
# Me → Pay: each period's button.
PAY_LABELS: dict[PayPeriod, str] = {
    "hour": "me.pay_hour",
    "week": "me.pay_week",
    "month": "me.pay_month",
    "year": "me.pay_year",
}
# Me → Language: each button, in LANGUAGES' order (each language by its own name).
LANGUAGE_LABELS: dict[Language, str] = {"hu": "me.language_hu", "en": "me.language_en"}
# The expected-salary suggestion counts the similar ads first seen this recently.
SIMILAR_WINDOW = timedelta(days=180)
_HERE = Path(__file__).parent


class SettingsIn(BaseModel):
    """Only the fields sent change (the web's CV switch sends one, Pay the other)."""

    cv_after_like: bool | None = None
    auto_approve_cv: bool | None = None  # 2026-12-14: no red mark → approved by itself
    pay_period: PayPeriod | None = None
    language: Language | None = None
    # Apply details (docs/plan-one-tap-apply.md): free text, copied into forms.
    apply_salary: str | None = Field(default=None, max_length=APPLY_DETAIL_LIMIT)
    apply_start: str | None = Field(default=None, max_length=APPLY_DETAIL_LIMIT)
    apply_sign_off: str | None = Field(default=None, max_length=APPLY_DETAIL_LIMIT)
    apply_salary_mode: SalaryMode | None = None
    apply_start_mode: StartMode | None = None
    apply_start_weeks: int | None = Field(default=None, ge=0, le=MAX_NOTICE_WEEKS)
    apply_start_date: date | None = None


class SettingsOut(BaseModel):
    cv_after_like: bool
    auto_approve_cv: bool = False
    pay_period: PayPeriod
    language: Language
    apply_salary: str = ""
    apply_start: str = ""
    apply_sign_off: str = ""
    apply_salary_mode: SalaryMode = "suggest"
    apply_start_mode: StartMode = "text"
    apply_start_weeks: int = 2
    apply_start_date: date | None = None


class FormIn(BaseModel):
    """The whole filter form (the app's Filters screen); places are one list of chips."""

    places: list[str]
    remote_ok: bool
    level: str | None
    max_years: int | None
    languages: list[str]
    hide_titles: list[str]
    # None: an app older than the student switch; what is stored stays.
    hide_students: bool | None = None
    student_words: list[str] | None = None


class PhotoIn(BaseModel):
    """The photo as base64 (no data: prefix): photo.js sends a 600 x 600 JPEG."""

    data: str = Field(max_length=1_400_000)


class PhotoOut(BaseModel):
    photo_at: str | None


class AddedIn(BaseModel):
    """A pasted ad: checked in the route, so each problem gets its own words."""

    text: str
    link: str | None = None


class AddedOut(BaseModel):
    decision_id: int
    posting_id: int
    short: bool  # under the CV maker's minimum: saved, but no CV can be made


class HeadingIn(BaseModel):
    title: str
    company: str | None = None


MAX_LINK_CHARS = 2_000


class SwipeIn(BaseModel):
    """Only what the user chose: the snapshot is computed here, never sent."""

    posting_id: int
    swipe: Swipe


def home_of(conn: sqlite3.Connection, profile_id: int) -> Town | None:
    """Home for distances: the approved master CV's town, Hungarian CV first. A draft
    doesn't count until it is approved (docs/plan-distance-sort.md)."""
    for language in ("hu", "en"):
        cv = approved_cv(conn, profile_id, language)
        if cv is not None and cv.contact.place:
            return home_town(cv.contact.place)
    return None


def create_app(settings: Settings) -> FastAPI:
    templates = Jinja2Templates(directory=_HERE / "templates")
    templates.env.globals.update(
        saved_title=saved_title,
        saved_search_text=saved_search_text,
        card_info=card_info,
        detail_info=detail_info,
        saved_row=saved_row,
        static_url=_static_urls(),
        icon=icon,
        t=t_html,
        tn=tn_html,
        js_strings=js_strings,
        language=current_language,
        t_in=t_in,
    )
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    style = load_style(settings.cv_style_path)

    @app.middleware("http")
    async def only_the_user(request: Request, call_next: RequestResponseEndpoint):
        response = await _checked(request, call_next)
        # No site may show these pages in a frame (clickjacking): that is what keeps
        # a cross-site GET harmless, since GETs never write.
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        response.headers["X-Frame-Options"] = "DENY"
        # A file is read only as the type it is sent as (no guessing a script out of
        # text), and a link out (an ad's page) doesn't tell the other site our path.
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    async def _checked(request: Request, call_next: RequestResponseEndpoint):
        # Trusted only because the app listens on loopback, behind `tailscale serve`.
        # The login picks the account; a login no account has gets nothing.
        account = await run_in_threadpool(
            account_for, request.headers.get(LOGIN_HEADER, "")
        )
        if account is None:
            # No account, so no language: both, Hungarian first.
            return PlainTextResponse(in_both("error.not_allowed"), status_code=403)
        request.state.account_id = account.id
        # Every word from here on is in the account's language, the refusals below too.
        use_language(account.language)
        # CSRF protection for writes: `tailscale serve` adds the login header to a
        # request that another site makes the phone's browser send, too. Two layers:
        # browsers mark such requests cross-site, and a JSON POST can't be sent
        # cross-site without a CORS preflight, which this app never answers. GETs
        # pass: the installed PWA's first load from the home screen can come marked
        # cross-site.
        if request.method == "POST":
            if request.headers.get("Sec-Fetch-Site") == "cross-site":
                return PlainTextResponse(t("error.cross_site"), status_code=403)
            content_type = request.headers.get("Content-Type", "")
            if content_type.split(";")[0].strip().lower() != "application/json":
                return PlainTextResponse(t("error.send_json"), status_code=415)
        return await call_next(request)

    def account_for(login: str) -> Account | None:
        with reading() as conn:
            return account_for_login(conn, login)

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

    @contextmanager
    def writing() -> Iterator[sqlite3.Connection]:
        # Only the POST routes write; the transaction commits when the block succeeds.
        conn = connect(settings.db_path)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def profile_of(request: Request) -> int:
        """The account the middleware found for this request's login."""
        return request.state.account_id

    # One whole feed is ranked at a time. Python's sqlite3 lets go of the GIL on
    # every row and takes it back, so feeds read in threads at the same time fight
    # over it on each of their thousands of rows: 4 at once took 13 s each, one
    # after another about 3 s for the last (roadmap §8, small open items).
    ranking = threading.Lock()

    def ranked_now(
        conn: sqlite3.Connection, profile_id: int, prefs: Sequence[Preference]
    ) -> FeedResult:
        with ranking:
            return ranked_jobs(conn, profile_id, prefs, now=datetime.now().astimezone())

    def feed_now(
        conn: sqlite3.Connection, profile_id: int
    ) -> tuple[FeedResult, list[Preference], Town | None]:
        """The ranked feed with each job's km from home, the enabled preferences it
        was ranked by, and home (None: no approved CV with a town that is found)."""
        prefs = account_preferences(conn, profile_id)
        result = ranked_now(conn, profile_id, prefs)
        home = home_of(conn, profile_id)
        result = dataclasses.replace(
            result,
            visible=with_distances(result.visible, home),
            hidden=with_distances(result.hidden, home),
        )
        return result, prefs, home

    def page(request: Request, name: str, conn: sqlite3.Connection, **context):
        theme = request.cookies.get(THEME_COOKIE)
        theme = theme if theme in THEME_COLORS else "dark"
        status = run_status(conn, now=datetime.now().astimezone())
        return templates.TemplateResponse(
            request,
            name,
            {
                "tab": name,
                "theme": theme,
                "theme_color": THEME_COLORS[theme],
                "status": status,
                **context,
            },
        )

    @app.get("/", response_class=HTMLResponse)
    def feed(request: Request) -> Response:
        # ?view= wins over the cookie, so the switch works without JS; the sort lives
        # in the address only (docs/plan-restyle.md, decision 7).
        view = request.query_params.get("view")
        if view not in VIEWS:
            view = request.cookies.get(VIEW_COOKIE)
        view = view if view in VIEWS else VIEWS[0]
        sort = request.query_params.get("sort")
        sort = sort if sort in SORTS else SORTS[0]
        with reading() as conn:
            result, prefs, home = feed_now(conn, profile_of(request))
            pay = pay_period(conn, profile_of(request))
            visible = result.visible
            shown, capped = list_rows(visible, sort) if view == "list" else ([], False)
            summary = salary_summary(shown)
            return page(
                request,
                "feed.html",
                conn,
                result=result,
                view=view,
                cards=visible[:FEED_CARDS] if view == "cards" else [],
                rows=[(job, row_info(job, summary, prefs, pay)) for job in shown],
                pay_period=pay,
                summary=summary,
                sorts=[(s, SORT_LABELS[s]) for s in SORTS],
                sort=sort,
                no_home=home is None,
                capped=capped,
                feed_list=FEED_LIST,
                next_run=next_run(datetime.now().astimezone()),
            )

    @app.get("/api/feed")
    def api_feed(request: Request, sort: Sort = "score") -> FeedOut:
        # List's rows as JSON for the Android app; an unknown sort is FastAPI's 422.
        with reading() as conn:
            result, prefs, _ = feed_now(conn, profile_of(request))
            return feed_out(result, prefs, sort, pay_period(conn, profile_of(request)))

    # The whole job list (Android's My searches suggests from it); registered before
    # /api/jobs/{posting_id}, which would take "list" for an id.
    def job_list() -> JobListOut:
        return JobListOut(
            jobs=[
                JobListItem(id=e.id, hu=e.hu, en=e.en, also=list(e.also), field=e.field)
                for e in load_jobs().values()
            ]
        )

    @app.get("/api/jobs/list")
    def api_job_list() -> JobListOut:
        return job_list()

    @app.get("/api/jobs/{posting_id}")
    def api_job(request: Request, posting_id: int) -> JobOut:
        # One feed job's detail, ranked now as the feed would rank it; a job already
        # decided still answers (Saved will open details too).
        with reading() as conn:
            prefs = account_preferences(conn, profile_of(request))
            now = datetime.now().astimezone()
            applied = applied_of(conn, profile_of(request), posting_id)
            job = own_job(conn, profile_of(request), posting_id, prefs, now=now)
            if job is None:
                job = active_job(conn, posting_id, prefs, now=now)
                if job is None or job.ranking.hidden:
                    raise HTTPException(404, t("error.job_gone"))
            (job,) = with_distances([job], home_of(conn, profile_of(request)))
            return job_out(job, pay_period(conn, profile_of(request)), applied)

    def own_job(
        conn: sqlite3.Connection,
        profile_id: int,
        posting_id: int,
        prefs: Sequence[Preference],
        *,
        now: datetime,
    ) -> FeedJob | None:
        """A job with a page of its own in Saved: added by hand, or applied to."""
        return added_job(conn, profile_id, posting_id, prefs, now=now) or applied_job(
            conn, profile_id, posting_id, prefs, now=now
        )

    def applied_of(
        conn: sqlite3.Connection, profile_id: int, posting_id: int
    ) -> AppliedInfo | None:
        """What an applied job's page adds; None for a job not applied to."""
        for row in saved_jobs(conn, profile_id):
            if row["posting_id"] == posting_id and row["applied_at"]:
                cv = tailored_for_decision(conn, profile_id, row["decision_id"])
                return applied_info(
                    row, brief_of(conn, posting_id), cv.id if cv else None
                )
        return None

    @app.get("/saved", response_class=HTMLResponse)
    def saved(request: Request, tab: str = "to_apply") -> Response:
        # Two tabs, as Android's (2026-11-19): To apply, or ?tab=applied. Anything else
        # is To apply.
        with reading() as conn:
            profile_id = profile_of(request)
            jobs = saved_jobs(conn, profile_id)
            cvs = saved_cvs(conn, profile_id, jobs)
            groups = saved_groups(jobs)
            if groups and groups[0].name == "saved":
                # To apply is the apply queue (docs/plan-one-tap-apply.md): the jobs
                # ready to apply first, the quickest route first.
                routes = saved_routes(conn, jobs)
                groups[0] = dataclasses.replace(
                    groups[0],
                    rows=queue_order(
                        groups[0].rows,
                        ready=lambda row: (
                            row["closed_at"] is None
                            and cvs[row["decision_id"]].stage == "approved"
                        ),
                        route=lambda row: routes[row["decision_id"]],
                    ),
                )
            return page(
                request,
                "saved.html",
                conn,
                jobs=jobs,
                groups=groups,
                tab="applied" if tab == "applied" else "saved",
                cvs=cvs,
                readings=reading_states(conn, profile_id),
            )

    @app.get("/saved/job/{posting_id}", response_class=HTMLResponse)
    def saved_job(request: Request, posting_id: int) -> Response:
        # The detail of a job added by hand or applied to (any other found job opens its
        # ad instead, and is 404 here, as another account's job is).
        with reading() as conn:
            profile_id = profile_of(request)
            prefs = account_preferences(conn, profile_id)
            now = datetime.now().astimezone()
            job = own_job(conn, profile_id, posting_id, prefs, now=now)
            if job is None:
                raise HTTPException(404, t("error.job_gone"))
            (job,) = with_distances([job], home_of(conn, profile_id))
            return page(
                request,
                "saved_job.html",
                conn,
                posting_id=posting_id,
                c=card_info(job, pay_period(conn, profile_id)),
                d=detail_info(job),
                applied=applied_of(conn, profile_id, posting_id),
            )

    @app.get("/saved/add", response_class=HTMLResponse)
    def add_page(request: Request) -> Response:
        with reading() as conn:
            return page(
                request,
                "added.html",
                conn,
                min_chars=MIN_AD_CHARS,
                max_chars=MAX_PASTE_CHARS,
            )

    def saved_cvs(
        conn: sqlite3.Connection, profile_id: int, jobs: Sequence[sqlite3.Row]
    ) -> dict[int, SavedCv]:
        """Each like's CV stage, with the words Saved shows for it."""
        requests = latest_for_decisions(conn, profile_id)
        stored = account_tailored(conn, profile_id)
        now = datetime.now().astimezone()
        return {
            (d := job["decision_id"]): saved_cv(
                tailored_stage(requests.get(d), (cv := stored.get(d)), decision_id=d),
                conn,
                cap=settings.ai_monthly_cap_usd,
                now=now,
                title=job["title"],
                company=job["company"],
                pdf_size=cv.pdf_size if cv else None,
                approved_at=cv.approved_at if cv else None,
            )
            for job in jobs
        }

    @app.get("/api/tailored")
    def api_tailored(request: Request) -> list[TailoredStateOut]:
        # What the Saved page polls while a CV is being written.
        with reading() as conn:
            profile_id = profile_of(request)
            ids = [row["decision_id"] for row in saved_jobs(conn, profile_id)]
            requests = latest_for_decisions(conn, profile_id)
            stored = account_tailored(conn, profile_id)
            return [
                tailored_stage(requests.get(d), stored.get(d), decision_id=d)
                for d in ids
            ]

    @app.get("/api/saved")
    def api_saved(request: Request) -> SavedOut:
        with reading() as conn:
            profile_id = profile_of(request)
            jobs = saved_jobs(conn, profile_id)
            return saved_out(
                jobs,
                saved_cvs(conn, profile_id, jobs),
                reading_states(conn, profile_id),
                saved_routes(conn, jobs),
            )

    def saved_routes(
        conn: sqlite3.Connection, jobs: Sequence[sqlite3.Row]
    ) -> dict[int, Route]:
        """Each like's apply route, from its link, its ad text and a hand pick."""
        texts = {
            row["id"]: row["detail_text"]
            for row in postings_with_ad(conn, [job["posting_id"] for job in jobs])
        }
        return {
            job["decision_id"]: route_of(job, texts.get(job["posting_id"]))
            for job in jobs
        }

    def liked_row(
        conn: sqlite3.Connection, profile_id: int, decision_id: int
    ) -> sqlite3.Row:
        row = next(
            (
                r
                for r in saved_jobs(conn, profile_id)
                if r["decision_id"] == decision_id
            ),
            None,
        )
        if row is None:
            raise HTTPException(404, t("error.no_saved_job"))
        return row

    def apply_kit(
        conn: sqlite3.Connection, profile_id: int, decision_id: int
    ) -> ApplyKitOut:
        row = liked_row(conn, profile_id, decision_id)
        ads = postings_with_ad(conn, [row["posting_id"]])
        stored = tailored_for_decision(conn, profile_id, decision_id)
        approved = stored if stored and stored.status == "approved" else None
        contact = None
        ad_text = ads[0]["detail_text"] if ads else None
        # The CV's language; without one, the ad's (as the worker would pick it).
        language = (
            approved.language
            if approved
            else cv_language(ad_text)
            if ad_text
            else account_language(conn, profile_id)
        )
        for lang in (language, "en" if language == "hu" else "hu"):
            master = approved_cv(conn, profile_id, lang)
            if master is not None:
                contact = master.contact
                break
        details = apply_details(conn, profile_id)
        today = datetime.now().astimezone().date()
        facts = latest_facts(conn, row["posting_id"])
        similar: list[Pay] = []
        # The list job, in either mode: the KSH reference shows whatever the source.
        job = list_job_for(
            picked_jobs(conn, profile_id),
            row["title"] or "",
            facts.job_type if facts is not None else "",
        )
        if facts is not None and details.salary_mode == "suggest":
            recent = pay_facts(conn, since=(today - SIMILAR_WINDOW).isoformat())
            similar = similar_pay(recent, row["posting_id"], facts, job)
        return kit_out(
            row,
            ad_text=ad_text,
            tailored=approved if approved and approved.has_pdf else None,
            contact=contact,
            details=details,
            worked=worked_out(
                details,
                facts=facts,
                similar=similar,
                language=language,
                today=today,
                birth=(
                    date.fromisoformat(contact.birth_date)
                    if contact and contact.birth_date
                    else None
                ),
                job=job,
            ),
        )

    @app.get("/apply/{decision_id}", response_class=HTMLResponse)
    def apply_page(request: Request, decision_id: int) -> Response:
        """The web's Apply: the route, the CV, the email or the page, and the kit."""
        with reading() as conn:
            profile_id = profile_of(request)
            row = liked_row(conn, profile_id, decision_id)
            kit = apply_kit(conn, profile_id, decision_id)
            answered = {field.key for field in kit.fields}
            return page(
                request,
                "apply.html",
                conn,
                kit=kit,
                title=saved_title(row) or t("saved.added_job"),
                company=row["company"],
                details_filled={"salary", "start"} <= answered,
            )

    @app.get("/api/decisions/{decision_id}/apply")
    def api_apply_kit(request: Request, decision_id: int) -> ApplyKitOut:
        """Everything Apply needs for one liked job: route, email draft, CV, fields."""
        with reading() as conn:
            return apply_kit(conn, profile_of(request), decision_id)

    @app.post("/api/decisions/{decision_id}/route")
    def api_apply_route(
        request: Request, decision_id: int, change: RouteIn
    ) -> ApplyKitOut:
        """Pick the route by hand (None: the app picks it again)."""
        profile_id = profile_of(request)
        with writing() as conn:
            if not set_apply_route(conn, profile_id, decision_id, change.route):
                raise HTTPException(404, t("error.no_saved_job"))
            return apply_kit(conn, profile_id, decision_id)

    def filters_now(conn: sqlite3.Connection, profile_id: int) -> FiltersView:
        """Read-only: every rule with what it does, and for a hide rule how many of
        the feed's jobs it hides (counted as if on when it is switched off)."""
        prefs = list_preferences(conn, profile_id)
        result = ranked_now(conn, profile_id, account_preferences(conn, profile_id))
        counts = hide_counts(result.visible + result.hidden, prefs)
        return filter_lines(prefs, counts, len(result.hidden))

    @app.get("/filters", response_class=HTMLResponse)
    def filters(request: Request) -> Response:
        # The form as Android's Filters screen; filters.js saves each change.
        with reading() as conn:
            profile_id = profile_of(request)
            form, state = get_form(conn, profile_id)
            shown = form_out(form)
            view = filters_now(conn, profile_id)
            ui = current_language()
            return page(
                request,
                "filters.html",
                conn,
                form=shown,
                state=state,
                draft_note=draft_note(conn, profile_id, state),
                hidden_now=view.hidden_now,
                language_labels={x: language_label(x, ui) for x in shown.languages},
                # Each field stops where the server's check would refuse.
                limits={
                    "places": MAX_PLACE_LENGTH,
                    "languages": MAX_LANGUAGE_LENGTH,
                    "hide_titles": MAX_HIDE_LENGTH,
                    "student_words": MAX_HIDE_LENGTH,
                },
            )

    def filters_reply(conn: sqlite3.Connection, profile_id: int) -> FiltersOut:
        form, state = get_form(conn, profile_id)
        out = filters_out(filters_now(conn, profile_id), form, state)
        out.draft_note = draft_note(conn, profile_id, state)
        ui = current_language()
        out.language_labels = {x: language_label(x, ui) for x in out.form.languages}
        return out

    @app.get("/api/filters")
    def api_filters(request: Request) -> FiltersOut:
        with reading() as conn:
            return filters_reply(conn, profile_of(request))

    @app.post("/api/filters/form")
    def api_filters_form(request: Request, change: FormIn) -> FiltersOut:
        try:
            # Job types left Filters (My searches): a save keeps the stored ones
            # until `job-finder jobs migrate` moves them.
            form = clean_form(
                change.places,
                change.remote_ok,
                (),
                change.level,
                change.max_years,
                change.languages,
                change.hide_titles,
                bool(change.hide_students),
                STUDENT_WORDS if change.student_words is None else change.student_words,
            )
        except FormError as error:
            # In the person's language (the CLI keeps the English str()).
            text = t(FORM_ERRORS[error.key], **error.values)
            raise HTTPException(422, text) from None
        except PreferenceError as error:
            raise HTTPException(422, t("filters.error.form", problem=error)) from None
        with writing() as conn:
            profile_id = profile_of(request)
            old_form, state = get_form(conn, profile_id)
            if old_form is None and list_preferences(
                conn, profile_id, enabled_only=True
            ):
                # Saving would replace rules imported by hand: convert them first.
                raise HTTPException(
                    409,
                    t(
                        "filters.error.convert_first",
                        command="job-finder filters convert",
                    ),
                )
            if old_form is not None and change.hide_students is None:
                form = form_with(form, hide_students=old_form.hide_students)
            if old_form is not None and change.student_words is None:
                form = form_with(form, student_words=old_form.student_words)
            if old_form is not None and old_form.job_types:
                form = form_with(form, job_types=old_form.job_types)
            # A save by hand settles an empty form; a filled one waits for its check.
            save_form(
                conn, profile_id, form, "confirmed" if state == "empty" else state
            )
            return filters_reply(conn, profile_id)

    @app.post("/api/filters/confirm")
    def api_filters_confirm(request: Request) -> FiltersOut:
        with writing() as conn:
            profile_id = profile_of(request)
            form, state = get_form(conn, profile_id)
            if form is None:
                raise HTTPException(409, t("filters.error.no_form"))
            if state != "confirmed":
                set_filter_state(conn, profile_id, "confirmed")
            return filters_reply(conn, profile_id)

    @app.get("/api/status")
    def api_status() -> StatusOut:
        # The same run the pages' status line and Me's banner show.
        now = datetime.now().astimezone()
        with reading() as conn:
            status = run_status(conn, now=now)
        upcoming = next_run(now)
        return StatusOut(
            run=None
            if status is None
            else RunOut(
                level=status.level,
                time=status.when,
                new=status.new,
                problems=status.problems,
                started=status.started,
            ),
            next_run=NextRunOut(today=upcoming.today, time=upcoming.time),
        )

    @app.get("/me", response_class=HTMLResponse)
    def me(request: Request) -> Response:
        with reading() as conn:
            state = cv_state_now(conn, profile_of(request))
            return page(
                request,
                "me.html",
                conn,
                cv_line=me_line(state),
                photo_at=(
                    photo_at(conn, profile_of(request))
                    if has_photo(conn, profile_of(request))
                    else None
                ),
            )

    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request) -> Response:
        """Pay, Language and the CV switch, opened from Me (as Android's Settings)."""
        with reading() as conn:
            profile_id = profile_of(request)
            return page(
                request,
                "settings.html",
                conn,
                cv_after_like=cv_after_like(conn, profile_id),
                auto_approve_cv=auto_approve(conn, profile_id),
                pay_period=pay_period(conn, profile_id),
                pay_choices=[(p, t(PAY_LABELS[p])) for p in PAY_PERIODS],
                language_choices=[
                    (lang, t(key)) for lang, key in LANGUAGE_LABELS.items()
                ],
                apply=apply_details(conn, profile_id),
                apply_limit=APPLY_DETAIL_LIMIT,
                max_notice_weeks=MAX_NOTICE_WEEKS,
            )

    def settings_of(conn: sqlite3.Connection, profile_id: int) -> SettingsOut:
        details = apply_details(conn, profile_id)
        return SettingsOut(
            cv_after_like=cv_after_like(conn, profile_id),
            auto_approve_cv=auto_approve(conn, profile_id),
            pay_period=pay_period(conn, profile_id),
            language=account_language(conn, profile_id),
            apply_salary=details.salary,
            apply_start=details.start,
            apply_sign_off=details.sign_off,
            apply_salary_mode=details.salary_mode,
            apply_start_mode=details.start_mode,
            apply_start_weeks=details.start_weeks,
            apply_start_date=details.start_date,
        )

    @app.get("/api/settings")
    def api_settings_now(request: Request) -> SettingsOut:
        with reading() as conn:
            return settings_of(conn, profile_of(request))

    @app.post("/api/settings")
    def api_settings(request: Request, change: SettingsIn) -> SettingsOut:
        profile_id = profile_of(request)
        with writing() as conn:
            if change.cv_after_like is not None:
                set_cv_after_like(conn, profile_id, change.cv_after_like)
            if change.auto_approve_cv is not None:
                set_auto_approve(conn, profile_id, change.auto_approve_cv)
            if change.pay_period is not None:
                set_pay_period(conn, profile_id, change.pay_period)
            if change.language is not None:
                set_language(conn, profile_id, change.language)
            set_apply_details(
                conn,
                profile_id,
                salary=change.apply_salary,
                start=change.apply_start,
                sign_off=change.apply_sign_off,
                salary_mode=change.apply_salary_mode,
                start_mode=change.apply_start_mode,
                start_weeks=change.apply_start_weeks,
                start_date=change.apply_start_date,
            )
            return settings_of(conn, profile_id)

    # ---- My searches: the jobs the account picked from the built-in list. The
    # collector searches all their names at the next night run; the web never fetches.

    def my_jobs(conn: sqlite3.Connection, profile_id: int) -> MyJobsOut:
        known = load_jobs()
        language = current_language()
        return MyJobsOut(
            jobs=[
                PickedJobOut(
                    id=job_id,
                    name=job_name(known[job_id], language),
                    field=known[job_id].field,
                )
                for job_id in picked_jobs(conn, profile_id)
            ],
            max_jobs=MAX_ACCOUNT_JOBS,
        )

    @app.get("/searches", response_class=HTMLResponse)
    def searches_page(request: Request) -> Response:
        with reading() as conn:
            return page(
                request,
                "searches.html",
                conn,
                mine=my_jobs(conn, profile_of(request)),
                job_list=[j.model_dump() for j in job_list().jobs],
            )

    @app.get("/api/searches")
    def api_searches(request: Request) -> MyJobsOut:
        with reading() as conn:
            return my_jobs(conn, profile_of(request))

    @app.post("/api/searches")
    def api_job_add(request: Request, pick: JobPickIn) -> MyJobsOut:
        profile_id = profile_of(request)
        with writing() as conn:
            try:
                pick_job(conn, profile_id, pick.job)
            except ValueError as error:
                reason = str(error)
                if reason == "duplicate":
                    raise HTTPException(409, t("searches.error.duplicate")) from None
                if reason == "full":
                    raise HTTPException(422, t("searches.error.too_many")) from None
                raise HTTPException(422, t("searches.error.unknown_job")) from None
            return my_jobs(conn, profile_id)

    @app.post("/api/searches/{job_id}/remove")
    def api_job_remove(request: Request, job_id: str) -> MyJobsOut:
        profile_id = profile_of(request)
        with writing() as conn:
            if not remove_job(conn, profile_id, job_id):
                raise HTTPException(404, t("searches.error.unknown"))
            return my_jobs(conn, profile_id)

    # ---- The CV photo: stored here, put into the PDF by the worker.

    @app.get("/me/photo")
    def me_photo(request: Request) -> Response:
        with reading() as conn:
            photo = photo_of(conn, profile_of(request))
        if photo is None:
            raise HTTPException(404, t("photo.none"))
        kind = "image/png" if photo.startswith(PNG_MARK) else "image/jpeg"
        return Response(photo, media_type=kind, headers={"Cache-Control": "no-store"})

    @app.post("/api/me/photo")
    def me_photo_set(request: Request, upload: PhotoIn) -> PhotoOut:
        try:
            data = base64.b64decode(upload.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, t("photo.error.type")) from None
        problem = photo_problem(data)
        if problem is not None:
            raise HTTPException(
                413 if problem == "photo.error.too_big" else 422, t(problem)
            )
        profile_id = profile_of(request)
        with writing() as conn:
            set_photo(conn, profile_id, data, at=datetime.now().astimezone())
            stamp = photo_at(conn, profile_id)
        empty_wal()  # the replaced photo leaves no copy in the WAL
        return PhotoOut(photo_at=stamp)

    @app.post("/api/me/photo/remove")
    def me_photo_remove(request: Request) -> PhotoOut:
        with writing() as conn:
            set_photo(conn, profile_of(request), None, at=datetime.now().astimezone())
        empty_wal()
        return PhotoOut(photo_at=None)

    # ---- The master CV: the page queues requests, the worker reads and translates.

    def cv_state_now(conn: sqlite3.Connection, profile_id: int) -> CvStateOut:
        now = datetime.now().astimezone()
        return cv_state(conn, profile_id, cap=settings.ai_monthly_cap_usd, now=now)

    def today() -> date:
        return datetime.now().astimezone().date()

    @app.get("/cv", response_class=HTMLResponse)
    def cv_page(request: Request) -> Response:
        # One language at a time, as Android: ?language= wins over the cookie (the
        # switch works without JS); a language with no CV shows the first one.
        profile_id = profile_of(request)
        wanted = request.query_params.get("language") or request.cookies.get(
            CV_LANGUAGE_COOKIE
        )
        with reading() as conn:
            state = cv_state_now(conn, profile_id)
            cv = shown_cv(state.cvs, wanted)
            sections = []
            if cv is not None:
                stored = get_cv(conn, profile_id, cv.id)
                assert stored is not None
                sections = cv_sections(stored, cv)
            languages = {code: t(key) for code, key in LANGUAGES.items()}
            response = page(
                request,
                "cv.html",
                conn,
                state=state,
                cv=cv,
                sections=sections,
                languages=languages,
                open=request.query_params.get("open"),
                section_line=section_line,
                section_flagged=section_flagged,
            )
        if cv is not None and request.query_params.get("language") == cv.language:
            response.set_cookie(
                CV_LANGUAGE_COOKIE,
                cv.language,
                max_age=60 * 60 * 24 * 365,
                samesite="strict",
            )
        return response

    @app.get("/cv/{cv_id}/edit", response_class=HTMLResponse)
    def cv_item_page(
        request: Request,
        cv_id: int,
        item: str | None = None,
        section: str | None = None,
    ) -> Response:
        # One item on its own page, as Android's edit page; Add when only a section.
        profile_id = profile_of(request)
        with reading() as conn:
            stored = get_cv(conn, profile_id, cv_id)
            if stored is None:
                raise HTTPException(404, t("cv.error.no_cv"))
            out = cv_out(stored, today=today())
            target = edit_target(cv_sections(stored, out), item, section)
            if target is None:
                raise HTTPException(404, t("cv.error.no_item"))
            view, shown, new = target
            back = f"/cv?language={out.language}&open={view.name}"
            return page(
                request,
                "cv_item.html",
                conn,
                cv=out,
                section=view,
                item=shown,
                new=new,
                back=back,
            )

    @app.get("/api/cv")
    def api_cv(request: Request) -> CvStateOut:
        with reading() as conn:
            return cv_state_now(conn, profile_of(request))

    @app.get("/api/cv/view")
    def api_cv_view(request: Request) -> CvViewOut:
        # The app's Master CV screen: the page's sections, as JSON.
        profile_id = profile_of(request)
        with reading() as conn:
            state = cv_state_now(conn, profile_id)
            shown = []
            for out in state.cvs:
                stored = get_cv(conn, profile_id, out.id)
                assert stored is not None
                shown.append(cv_shown(stored, out))
            return CvViewOut(state=state, cvs=shown)

    @app.post("/api/cv/import")
    def cv_import(request: Request, upload: ImportIn) -> RequestOut:
        try:
            data = base64.b64decode(upload.pdf_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(400, t("cv.error.not_pdf")) from None
        if len(data) > MAX_PDF_BYTES:
            raise HTTPException(413, t("cv.error.too_big"))
        if not data.startswith(b"%PDF-"):
            raise HTTPException(400, t("cv.error.not_pdf"))
        profile_id = profile_of(request)
        now = datetime.now().astimezone()
        with writing() as conn:
            if open_request(conn, profile_id, "cv_import") is not None:
                raise HTTPException(409, t("cv.error.busy"))
            drop_pdfs(conn, profile_id)  # an older upload is replaced by this one
            request_id = queue_request(
                conn,
                profile_id,
                "cv_import",
                at=now,
                input=data,
                input_name=upload.filename[:200],
            )
            queued = open_request(conn, profile_id, "cv_import")
            assert queued is not None and queued.id == request_id
            out = request_out(conn, queued, cap=settings.ai_monthly_cap_usd, now=now)
        empty_wal()  # the older PDF's bytes leave the WAL too
        return out

    @app.post("/api/cv/{cv_id}/field")
    def cv_field(request: Request, cv_id: int, change: FieldIn) -> CvOut:
        now = datetime.now().astimezone()
        with writing() as conn:
            try:
                stored = edit_field(
                    conn, profile_of(request), cv_id, change.path, change.value, at=now
                )
            except BadPath as exc:
                raise HTTPException(422, bad_value_text(exc)) from None
            if stored is None:
                raise HTTPException(404, t("cv.error.no_cv"))
            return cv_out(stored, today=today())

    @app.post("/api/cv/{cv_id}/fields")
    def cv_fields(request: Request, cv_id: int, change: FieldsIn) -> CvOut:
        # The web's contact and summary pages: every changed field in one transaction,
        # so a refused one (the HTTPException rolls back) leaves none of them saved.
        now = datetime.now().astimezone()
        with writing() as conn:
            stored = None
            for path, value in change.values.items():
                try:
                    stored = edit_field(
                        conn, profile_of(request), cv_id, path, value, at=now
                    )
                except BadPath as exc:
                    raise HTTPException(422, bad_value_text(exc)) from None
                if stored is None:
                    raise HTTPException(404, t("cv.error.no_cv"))
            assert stored is not None  # FieldsIn has at least one field
            return cv_out(stored, today=today())

    @app.post("/api/cv/{cv_id}/item")
    def cv_item(request: Request, cv_id: int, change: ItemIn) -> CvOut:
        # The app's edit page: one item's fields at once.
        now = datetime.now().astimezone()
        with writing() as conn:
            try:
                stored = save_item(
                    conn, profile_of(request), cv_id, change.item, change.values, at=now
                )
            except BadPath as exc:
                raise HTTPException(422, bad_value_text(exc)) from None
            if stored is None:
                raise HTTPException(404, t("cv.error.no_cv"))
            return cv_out(stored, today=today())

    @app.post("/api/cv/{cv_id}/add")
    def cv_add(request: Request, cv_id: int, new: AddIn) -> CvOut:
        now = datetime.now().astimezone()
        with writing() as conn:
            try:
                stored = add_item(
                    conn, profile_of(request), cv_id, new.section, new.values, at=now
                )
            except BadPath as exc:
                raise HTTPException(422, bad_value_text(exc)) from None
            if stored is None:
                raise HTTPException(404, t("cv.error.no_cv"))
            return cv_out(stored, today=today())

    @app.post("/api/cv/mirror/retry")
    def cv_mirror_retry(request: Request) -> RequestOut:
        # A failed or refused mirror goes again with the same changes.
        profile_id = profile_of(request)
        now = datetime.now().astimezone()
        with writing() as conn:
            if not resend_mirrors(conn, profile_id, at=now):
                raise HTTPException(409, t("cv.error.no_retry"))
            queued = latest_request(conn, profile_id, "cv_mirror")
            assert queued is not None
            return request_out(conn, queued, cap=settings.ai_monthly_cap_usd, now=now)

    @app.post("/api/cv/{cv_id}/remove")
    def cv_remove(request: Request, cv_id: int, item: PathIn) -> CvOut:
        with writing() as conn:
            try:
                stored = remove_item(conn, profile_of(request), cv_id, item.path)
            except BadPath as exc:
                raise HTTPException(422, bad_value_text(exc)) from None
            if stored is None:
                raise HTTPException(404, t("cv.error.no_cv"))
            return cv_out(stored, today=today())

    @app.post("/api/cv/{cv_id}/approve")
    def cv_approve(request: Request, cv_id: int) -> CvOut:
        profile_id = profile_of(request)
        now = datetime.now().astimezone()
        with writing() as conn:
            before = get_cv(conn, profile_id, cv_id)
            stored = approve(conn, profile_id, cv_id, at=now)
            if before is None or stored is None:
                raise HTTPException(404, t("cv.error.no_cv"))
            if stored.origin == "import" and translation_due(
                conn, profile_id, stored.language, newly=before.status == "draft"
            ):
                queue_request(
                    conn, profile_id, "cv_translate", at=now, source_cv_id=stored.id
                )
            # The first approved import of an account with no filters fills the form
            # in; once a draft is made (or the person saved a form) it is theirs.
            if (
                stored.origin == "import"
                and get_form(conn, profile_id)[1] == "empty"
                and open_request(conn, profile_id, "filters_draft") is None
            ):
                queue_request(
                    conn, profile_id, "filters_draft", at=now, source_cv_id=stored.id
                )
            out = cv_out(stored, today=now.date())
        empty_wal()  # approving deleted the uploaded PDF
        return out

    def translation_due(
        conn: sqlite3.Connection, profile_id: int, language: str, *, newly: bool
    ) -> bool:
        """Should an approved import start the other language?

        Yes when that language has no CV yet (approving again retries a translation
        that failed), and when a newly approved import replaces the facts a translation
        was made from. Never over a CV the author imported in that language, and not
        while a translation is under way.
        """
        if open_request(conn, profile_id, "cv_translate") is not None:
            return False
        other = "en" if language == "hu" else "hu"
        origins = {
            row[0]
            for row in conn.execute(
                "SELECT origin FROM master_cvs WHERE profile_id = ? AND language = ?",
                (profile_id, other),
            )
        }
        if "import" in origins:
            return False
        return not origins or newly

    def empty_wal() -> None:
        conn = connect(settings.db_path)
        try:
            checkpoint_wal(conn)
        finally:
            conn.close()

    # The PWA posts to /decisions, the Android app to /api/decisions: one handler.
    @app.post("/decisions")
    @app.post("/api/decisions")
    def decide(request: Request, choice: SwipeIn) -> DecisionOut:
        now = datetime.now().astimezone()
        with writing() as conn:
            profile_id = profile_of(request)
            prefs = account_preferences(conn, profile_id)
            # Ranked again now, as the feed would: the phone's page may be old.
            job = active_job(conn, choice.posting_id, prefs, now=now)
            if job is None:
                raise HTTPException(404, t("error.job_gone"))
            if job.row["first_run_id"] in runs_in_progress(conn, now=now):
                raise HTTPException(409, t("error.run_reading"))
            try:
                decision_id = add_decision(
                    conn,
                    profile_id,
                    choice.posting_id,
                    choice.swipe,
                    job.ranking,
                    job.view.facts_source,
                    prefs_fingerprint(prefs),
                    at=now,
                )
            except AlreadyDecided:
                raise HTTPException(409, t("error.already_decided")) from None
            # A like starts the CV in the same transaction, so a like never lacks it.
            if (
                choice.swipe == "like"
                and cv_after_like(conn, profile_id)
                and any(approved_cv(conn, profile_id, lang) for lang in ("hu", "en"))
            ):
                queue_request(
                    conn, profile_id, "cv_tailor", at=now, decision_id=decision_id
                )
        return DecisionOut(decision_id=decision_id)

    @app.post("/api/decisions/{decision_id}/cv")
    def make_cv(request: Request, decision_id: int) -> TailoredStateOut:
        # "Make CV", and "Try again" after a failure: the worker does the rest.
        profile_id = profile_of(request)
        with writing() as conn:
            liked = conn.execute(
                "SELECT applied_at FROM decisions WHERE id = ? AND profile_id = ?"
                " AND swipe = 'like'",
                (decision_id, profile_id),
            ).fetchone()
            if liked is None:
                raise HTTPException(404, t("error.no_saved_job"))
            if liked["applied_at"]:
                raise HTTPException(409, t("cv.error.already_sent"))
            stored = tailored_for_decision(conn, profile_id, decision_id)
            if stored is not None and stored.status == "sent":
                raise HTTPException(409, t("cv.error.already_sent"))
            if open_request_for(conn, profile_id, decision_id) is not None:
                raise HTTPException(409, t("cv.error.busy"))
            queue_request(
                conn,
                profile_id,
                "cv_tailor",
                at=datetime.now().astimezone(),
                decision_id=decision_id,
            )
            queued = open_request_for(conn, profile_id, decision_id)
            return tailored_stage(queued, stored, decision_id=decision_id)

    # ---- The tailored CV's check screen ----------------------------------------

    def draft_or_error(
        conn: sqlite3.Connection, profile_id: int, tailored_id: int
    ) -> StoredTailored:
        stored = get_tailored(conn, profile_id, tailored_id)
        if stored is None:
            raise HTTPException(404, t("cv.tailored.gone"))
        if stored.status != "draft":
            raise HTTPException(409, t("cv.error.not_ready"))
        return stored

    def checked_out(
        conn: sqlite3.Connection, profile_id: int, tailored_id: int
    ) -> TailoredOut:
        stored = get_tailored(conn, profile_id, tailored_id)
        if stored is None:
            raise HTTPException(404, t("cv.tailored.gone"))
        return check(conn, stored, style).out

    @app.get("/cv/tailored/{tailored_id}", response_class=HTMLResponse)
    def tailored_page(request: Request, tailored_id: int) -> Response:
        with reading() as conn:
            stored = get_tailored(conn, profile_of(request), tailored_id)
            if stored is None:
                response = page(request, "tailored.html", conn, checked=None)
                response.status_code = 404
                return response
            checked = check(conn, stored, style)
            sections, other = tailored_sections(checked)
            return page(
                request,
                "tailored.html",
                conn,
                checked=checked,
                out=checked.out,
                sections=sections,
                other=other,
                open=request.query_params.get("open"),
                section_alert=tailored_alert,
                section_line=tailored_line,
            )

    @app.get("/api/tailored/{tailored_id}")
    def api_tailored_one(request: Request, tailored_id: int) -> TailoredOut:
        with reading() as conn:
            return checked_out(conn, profile_of(request), tailored_id)

    @app.get("/api/tailored/{tailored_id}/view")
    def api_tailored_view(request: Request, tailored_id: int) -> TailoredViewOut:
        # The app's check screen: the page's sections and marks, as JSON.
        with reading() as conn:
            stored = get_tailored(conn, profile_of(request), tailored_id)
            if stored is None:
                raise HTTPException(404, t("cv.tailored.gone"))
            return tailored_view(check(conn, stored, style))

    @app.post("/api/tailored/{tailored_id}/field")
    def tailored_field(
        request: Request, tailored_id: int, change: FieldIn
    ) -> TailoredOut:
        profile_id = profile_of(request)
        with writing() as conn:
            draft_or_error(conn, profile_id, tailored_id)
            try:
                edit_tailored(conn, profile_id, tailored_id, change.path, change.value)
            except BadPath as exc:
                raise HTTPException(422, bad_value_text(exc)) from None
            return checked_out(conn, profile_id, tailored_id)

    @app.post("/api/tailored/{tailored_id}/remove")
    def tailored_remove(
        request: Request, tailored_id: int, item: PathIn
    ) -> TailoredOut:
        profile_id = profile_of(request)
        with writing() as conn:
            draft_or_error(conn, profile_id, tailored_id)
            try:
                remove_tailored_item(conn, profile_id, tailored_id, item.path)
            except BadPath as exc:
                raise HTTPException(422, bad_value_text(exc)) from None
            return checked_out(conn, profile_id, tailored_id)

    @app.post("/api/tailored/{tailored_id}/confirm")
    def tailored_confirm(
        request: Request, tailored_id: int, item: PathIn
    ) -> TailoredOut:
        profile_id = profile_of(request)
        with writing() as conn:
            stored = draft_or_error(conn, profile_id, tailored_id)
            yellow = {
                m.path for m in check(conn, stored, style).marks if m.zone == "yellow"
            }
            if item.path not in yellow:
                raise HTTPException(422, t("cv.error.bad_field"))
            confirm(conn, profile_id, tailored_id, item.path)
            return checked_out(conn, profile_id, tailored_id)

    def photo_changed(
        conn: sqlite3.Connection, profile_id: int, stored: StoredTailored
    ) -> bool:
        """Was the photo set or removed after the draft's PDF was drawn?"""
        changed = photo_at(conn, profile_id)
        return changed is not None and datetime.fromisoformat(
            changed
        ) > datetime.fromisoformat(stored.created_at)

    @app.post("/api/tailored/{tailored_id}/approve")
    def tailored_approve(request: Request, tailored_id: int) -> TailoredOut:
        profile_id = profile_of(request)
        now = datetime.now().astimezone()
        with writing() as conn:
            stored = draft_or_error(conn, profile_id, tailored_id)
            checked = check(conn, stored, style)
            if not checked.out.can_approve:
                raise HTTPException(409, t("cv.error.not_ready"))
            if fresh_pdf(checked) and not photo_changed(conn, profile_id, stored):
                set_status(conn, tailored_id, "approved", at=now)
            else:
                set_status(conn, tailored_id, "rendering", at=now)
                queue_request(
                    conn,
                    profile_id,
                    "cv_render",
                    at=now,
                    decision_id=stored.decision_id,
                    tailored_id=tailored_id,
                )
            return checked_out(conn, profile_id, tailored_id)

    @app.get("/cv/tailored/{tailored_id}/pdf")
    def tailored_pdf_file(request: Request, tailored_id: int) -> Response:
        profile_id = profile_of(request)
        with reading() as conn:
            pdf = tailored_pdf(conn, profile_id, tailored_id)
            stored = get_tailored(conn, profile_id, tailored_id)
            if pdf is None or stored is None:
                raise HTTPException(404, t("cv.tailored.gone"))
            job = check(conn, stored, style).out
        filename = pdf_filename(job.title, job.company)
        return Response(
            pdf,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    @app.post("/decisions/{decision_id}/undo")
    @app.post("/api/decisions/{decision_id}/undo")
    def undo(request: Request, decision_id: int) -> UndoneOut:
        with writing() as conn:
            if not undo_last(conn, profile_of(request), decision_id):
                raise HTTPException(409, t("error.undo_not_last"))
        empty_wal()  # the undone like's tailored CV leaves no copy in the WAL
        return UndoneOut(undone=decision_id)

    @app.post("/decisions/{decision_id}/applied")
    @app.post("/api/decisions/{decision_id}/applied")
    def applied(request: Request, decision_id: int) -> AppliedOut:
        profile_id = profile_of(request)
        now = datetime.now().astimezone()
        with writing() as conn:
            try:
                applied_at = mark_applied(
                    conn, profile_id, decision_id, at=now, by="hand"
                )
            except NotALike:
                raise HTTPException(409, t("error.applied_not_like")) from None
            if applied_at is None:
                raise HTTPException(404, t("error.no_saved_job"))
            # The CV is kept as sent (text only) or dropped, with its PDF.
            send(conn, profile_id, decision_id, at=now)
        empty_wal()  # the PDF's bytes leave the WAL too
        return applied_out(decision_id, applied_at)

    # ---- Jobs added by hand (docs/plan-add-job.md) -----------------------------------

    @app.post("/api/added")
    def add_by_hand(request: Request, added: AddedIn) -> AddedOut:
        text = added.text.strip()
        link = (added.link or "").strip() or None
        if not text:
            raise HTTPException(422, t("added.blank"))
        if len(text) > MAX_PASTE_CHARS:
            raise HTTPException(422, t("added.too_long"))
        if link is not None and (
            not link.lower().startswith(("http://", "https://"))
            or len(link) > MAX_LINK_CHARS
        ):
            raise HTTPException(422, t("added.bad_link"))
        profile_id = profile_of(request)
        now = datetime.now().astimezone()
        with writing() as conn:
            job = add_job(conn, profile_id, text=text, link=link, at=now)
            # As a like does; queued after job_read, so the facts are read first.
            if cv_after_like(conn, profile_id) and any(
                approved_cv(conn, profile_id, lang) for lang in ("hu", "en")
            ):
                queue_request(
                    conn, profile_id, "cv_tailor", at=now, decision_id=job.decision_id
                )
        short = len("".join(text.split())) < MIN_AD_CHARS
        return AddedOut(
            decision_id=job.decision_id, posting_id=job.posting_id, short=short
        )

    @app.post("/api/added/{decision_id}/heading", status_code=204)
    def added_heading(request: Request, decision_id: int, heading: HeadingIn) -> None:
        title = heading.title.strip()
        if not title or len(title) > 200 or len((heading.company or "").strip()) > 200:
            raise HTTPException(422, t("added.bad_heading"))
        with writing() as conn:
            if not set_heading(
                conn,
                profile_of(request),
                decision_id,
                title=title,
                company=heading.company,
            ):
                raise HTTPException(404, t("error.no_saved_job"))

    @app.post("/api/added/{decision_id}/read", status_code=204)
    def added_read(request: Request, decision_id: int) -> None:
        now = datetime.now().astimezone()
        with writing() as conn:
            outcome = read_again(conn, profile_of(request), decision_id, at=now)
        if outcome == "unknown":
            raise HTTPException(404, t("error.no_saved_job"))
        if outcome == "busy":
            raise HTTPException(409, t("added.busy"))

    @app.post("/api/added/{decision_id}/remove", status_code=204)
    def added_remove(request: Request, decision_id: int) -> None:
        with writing() as conn:
            outcome = remove_added(conn, profile_of(request), decision_id)
        if outcome == "unknown":
            raise HTTPException(404, t("error.no_saved_job"))
        if outcome == "applied":
            raise HTTPException(409, t("added.applied"))
        empty_wal()  # the pasted text leaves the WAL too

    @app.post("/api/decisions/{decision_id}/remove", status_code=204)
    def saved_remove(request: Request, decision_id: int) -> None:
        """Remove from Saved (2026-12-14): the like becomes a pass, so the job doesn't
        come back to the Feed; its CV goes. A job added by hand is deleted whole."""
        profile_id = profile_of(request)
        with writing() as conn:
            outcome = unsave(conn, profile_id, decision_id)
            if outcome == "added":
                outcome = remove_added(conn, profile_id, decision_id)
        if outcome == "unknown":
            raise HTTPException(404, t("error.no_saved_job"))
        if outcome == "applied":
            raise HTTPException(409, t("added.applied"))
        empty_wal()  # the CV leaves no copy in the WAL

    @app.get("/sw.js")
    def service_worker() -> FileResponse:
        # At the root, not under /static/: a worker only sees pages below its own
        # path. no-cache: the phone checks for a new version on every visit.
        return FileResponse(
            _HERE / "static" / "sw.js",
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/manifest.webmanifest")
    def manifest() -> FileResponse:
        return FileResponse(
            _HERE / "static" / "manifest.webmanifest",
            media_type="application/manifest+json",
        )

    @app.get("/offline", response_class=HTMLResponse)
    def offline(request: Request) -> Response:
        # No DB: the service worker caches this page to show when the app is down.
        return templates.TemplateResponse(request, "offline.html")

    app.mount("/static", _Static(directory=_HERE / "static"), name="static")
    return app


class _Static(StaticFiles):
    """Static files; a versioned one is kept by the phone for good. A ?v= URL changes
    with its file (static_url()), and the fonts carry their version in their names, so
    neither needs a re-check over Tailscale on every page (the R5 phone check)."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        versioned = b"v=" in scope.get("query_string", b"") or path.startswith("fonts/")
        if response.status_code == 200 and versioned:
            response.headers["Cache-Control"] = KEEP_FOR_GOOD
        return response


def _static_urls() -> Callable[[str], str]:
    """static_url("swipe.js") → "/static/swipe.js?v=<hash>", hashed once at start.

    A new file means a new URL, so after a deploy the phone can't keep an old
    script next to the new pages.
    """
    versions = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()[:8]
        for path in (_HERE / "static").iterdir()
        if path.is_file()
    }
    return lambda name: f"/static/{name}?v={versions[name]}"


def icon(name: str, *, filled: bool = False) -> Markup:
    """A Material Symbols icon by its ligature name; it must be in fonts/icons.txt."""
    css = "jf-icon is-filled" if filled else "jf-icon"
    return Markup('<span class="{}" aria-hidden="true">{}</span>').format(css, name)


@dataclass(frozen=True)
class RunStatus:
    """The latest run as the top of every page shows it: a quiet line or a banner."""

    level: Literal["ok", "going", "stuck", "warning", "failed"]
    when: str  # "Today 07:00", "Tue 21 Oct 07:00"
    new: int
    problems: list[str]
    started: str  # ISO 8601 with offset, to the second: the app's morning notification


# health.Problem.key -> its text (the strings tests read these).
RUN_PROBLEMS = {
    key.removeprefix("run_problem."): key
    for key in (
        "run_problem.no_searches",
        "run_problem.refused",
        "run_problem.all_failed",
        "run_problem.none_parsed",
        "run_problem.no_results",
        "run_problem.cards_unparsed",
        "run_problem.search_error",
        "run_problem.no_cards",
        "run_problem.quiet_board",
        "run_problem.sources_off",
        "run_problem.ads_refused",
        "run_problem.ads_unreadable",
        "run_problem.no_key",
        "run_problem.ai_stopped",
        "run_problem.ai_failed",
        "run_problem.not_translated",
        "run_problem.crashed",
        "run_problem.night_late",
    )
}


def run_problem(problem: Mapping[str, Any]) -> str:
    """A run's stored problem in the app's language; one stored before `key` existed
    (or with a key this version doesn't know) as its English message."""
    key = RUN_PROBLEMS.get(problem.get("key", ""))
    return t(key, **problem["values"]) if key else problem["message"]


def run_status(conn: sqlite3.Connection, *, now: datetime) -> RunStatus | None:
    """A failed run must not look like a quiet day; None before the first run."""
    runs = recent_runs(conn, limit=1)
    if not runs:
        return None
    run = runs[0]
    started = datetime.fromisoformat(run["started_at"])
    level = run["status"]
    if level == "running":
        # The same guard as the feed's: a run this old crashed without a word.
        level = "going" if now - started < RUN_GUARD else "stuck"
    return RunStatus(
        level=level,
        when=run_time(started, now),
        new=run["new_postings"],
        problems=[run_problem(p) for p in json.loads(run["problems"])],
        started=started.isoformat(timespec="seconds"),
    )


@dataclass(frozen=True)
class NextRun:
    today: bool  # False: tomorrow
    time: str


def next_run(now: datetime) -> NextRun:
    """When the next run's jobs should be there, for the empty Feed."""
    return NextRun(today=f"{now:%H:%M}" < JOBS_READY_AT, time=JOBS_READY_AT)


def run_time(started: datetime, now: datetime) -> str:
    """Absolute, 24-hour: "Today 07:00", "Yesterday 07:00", "Tue 21 Oct 07:00"."""
    # Local time with that day's offset: now.tzinfo is a fixed offset (today's DST or not).
    started = started.astimezone()
    clock = f"{started:%H:%M}"
    days = (now.date() - started.date()).days
    if days == 0:
        return t("time.today", time=clock)
    if days == 1:
        return t("time.yesterday", time=clock)
    # Names from the catalogue, not strftime: %a follows the server's locale.
    weekday = t("time.weekdays").split()[started.weekday()]
    month = t("time.months").split()[started.month - 1]
    key = "time.date" if started.year == now.year else "time.date_year"
    return t(
        key,
        weekday=weekday,
        day=started.day,
        month=month,
        year=started.year,
        time=clock,
    )
