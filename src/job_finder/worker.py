"""The worker: picks up AI request rows, calls Claude, stores the result.

The web app only writes request rows and stays offline; this is the one long-running
process that talks to the AI for CVs. Each step commits, so a crash leaves at most one
request `running`, and the next start marks it failed.
"""

import json
import logging
import signal
import sqlite3
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Literal, Protocol

import typst
from pydantic import BaseModel

from job_finder.added_title import fallback_title
from job_finder.brief import BriefWriter
from job_finder.config import Settings
from job_finder.cv.ad import ad_problem, cv_language
from job_finder.cv.ai import (
    CV_IMPORT_VERSION,
    CV_MIRROR_VERSION,
    CV_TAILOR_VERSION,
    CV_TRANSLATE_VERSION,
    FILTERS_DRAFT_VERSION,
    CvInvalid,
)
from job_finder.cv.checks import changed_words, contact_in_body
from job_finder.cv.headline import headline_for, looks_english
from job_finder.cv.mirror import Change, copied_fields, item_path
from job_finder.cv.model import Contact, ImportAnswer, MasterCV
from job_finder.cv.paths import BadPath, get_at, set_at
from job_finder.cv.pdf import PdfRefused, pdf_text
from job_finder.cv.render import render_pdf
from job_finder.cv.style import SectionSet, Style, section_set_for
from job_finder.cv.tailor_checks import ad_names, rule_problems, tailor_marks
from job_finder.cv.tailored import TailorAnswer, TailoredCV, build_tailored
from job_finder.db.accounts import auto_approve, daily_limit_of, login_of, photo_of
from job_finder.db.added import added_text, drop_orphans
from job_finder.db.cv import (
    approved_cv,
    get_cv,
    mirror_target,
    replace_body,
    save_draft,
)
from job_finder.db.extractions import (
    latest_extraction,
    latest_facts,
    log_ai_call,
    save_extraction,
)
from job_finder.db.jobs import picked_jobs, set_jobs
from job_finder.db.postings import postings_with_ad
from job_finder.db.preferences import get_form, save_form
from job_finder.db.requests import (
    AI_KINDS,
    AiRequest,
    Status,
    account_spend_usd,
    checkpoint_wal,
    claim_next,
    drop_pdfs,
    fail_stale,
    finish_request,
    limit_refusals,
    open_request,
    queue_request,
    request_input,
    resend_mirrors,
    worker_spend_usd,
)
from job_finder.db.tailored import (
    expire,
    get_tailored,
    job_live,
    save_tailored,
    set_status,
)
from job_finder.enrich import EXTRACT_ATTEMPTS
from job_finder.extract.ai import (
    AdInput,
    ExtractionInvalid,
    ExtractorUnavailable,
    FactExtractor,
    Usage,
)
from job_finder.extract.facts import Facts
from job_finder.extract.heading import HEADING_VERSION, HeadingReader
from job_finder.jobs import jobs_for, match_text
from job_finder.rank.feed import families_read
from job_finder.rank.form import FilterSuggestion, draft_form

log = logging.getLogger(__name__)


class Reader(Protocol):
    model: str

    def read_cv(self, text: str) -> tuple[ImportAnswer, Usage]: ...

    def translate_cv(
        self, cv: MasterCV, *, to: Literal["hu", "en"]
    ) -> tuple[MasterCV, Usage]: ...

    def translate_texts(
        self, texts: list[list[str]], *, to: Literal["hu", "en"]
    ) -> tuple[list[list[str]], Usage]: ...

    def suggest_filters(self, cv: MasterCV) -> tuple[FilterSuggestion, Usage]: ...


class TailorLike(Protocol):
    model: str

    def tailor_cv(
        self,
        master: MasterCV,
        ad_text: str,
        *,
        language: Literal["hu", "en"],
        sections: SectionSet,
        problems: Sequence[str] = (),
        banned: Sequence[str] = (),
    ) -> tuple[TailorAnswer, Usage]: ...


# The fact extractor for the role families read now (they change with Filters).
FactsFor = Callable[[Sequence[str]], FactExtractor]


class _Model(Protocol):
    model: str


class _Failed(Exception):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class _Cancelled(Exception):
    """The liked job was un-liked while its CV was written: nothing to store."""


class _AiDown(Exception):
    """The AI can't be reached (or refused the key): a second call would fail too."""


# What one request of each AI kind likely costs, in US dollars (from `ai_calls`,
# rounded up). A limit refuses a request that would pass it, not only one already over.
EXPECTED_USD: Mapping[str, float] = {
    "cv_import": 0.03,
    "cv_translate": 0.03,
    "cv_mirror": 0.03,
    "cv_tailor": 0.02,
    "filters_draft": 0.01,
    "job_read": 0.001,
}


def expected_usd(kind: str) -> float:
    """The likely cost of one request of this AI kind."""
    return EXPECTED_USD[kind]


def process_next(
    conn: sqlite3.Connection,
    reader: Reader,
    settings: Settings,
    *,
    now: datetime,
    tailor: TailorLike | None = None,
    style: Style | None = None,
    facts_for: FactsFor | None = None,
    heading: HeadingReader | None = None,
    free_tailor: TailorLike | None = None,
) -> bool:
    """Handle the oldest queued request; False when there is none.

    `free_tailor` writes the CVs of the accounts in `settings.free_cv_logins`.
    """
    with conn:
        request = claim_next(conn, at=now)
    if request is None:
        return False
    log.info(
        "request #%d (%s) for account #%d", request.id, request.kind, request.profile_id
    )
    free = (
        request.kind == "cv_tailor"
        and free_tailor is not None
        and login_of(conn, request.profile_id) in settings.free_cv_logins
    )
    # A subscription CV costs nothing; only a fallback to the API would.
    expected = expected_usd(request.kind) if request.kind in AI_KINDS else 0.0
    if free:
        expected = 0.0
    if (
        request.kind in AI_KINDS
        and worker_spend_usd(conn, now=now) + expected > settings.ai_monthly_cap_usd
    ):
        if request.kind == "job_read":
            _name_unread(conn, request)
        _end(conn, request, "refused", "cv.error.cap", now=now)
        return True
    if request.kind in AI_KINDS and account_spend_usd(
        conn, request.profile_id, now=now
    ) + expected > daily_limit_of(
        conn, request.profile_id, default=settings.ai_daily_limit_usd
    ):
        if request.kind == "job_read":
            _name_unread(conn, request)
        _end(conn, request, "refused", "cv.error.daily_limit", now=now)
        return True
    try:
        result: int | None = None
        if request.kind == "cv_import":
            result = _import(conn, reader, request, now=now)
        elif request.kind == "cv_translate":
            result = _translate(conn, reader, request, now=now)
        elif request.kind == "cv_mirror":
            result = _mirror(conn, reader, request, now=now)
        elif request.kind == "filters_draft":
            _filters_draft(conn, reader, request, now=now)
        elif request.kind == "job_read":
            assert facts_for is not None and heading is not None
            _read_added(conn, facts_for, heading, request, now=now)
        else:
            assert tailor is not None and style is not None
            if request.kind == "cv_tailor":
                chosen = free_tailor if free and free_tailor is not None else tailor
                _tailor(conn, chosen, request, style, now=now)
            else:
                _render(conn, request, style, now=now)
    except _Cancelled:
        # The request row went with the decision (ON DELETE CASCADE).
        log.info("request #%d cancelled (like undone)", request.id)
        return True
    except _Failed as failed:
        log.warning("request #%d failed: %s", request.id, failed.key)
        _end(conn, request, "failed", failed.key, now=now)
        return True
    except Exception:
        # Whatever else goes wrong fails this request, not the worker and the queue.
        log.exception("request #%d failed unexpectedly", request.id)
        if conn.in_transaction:
            conn.rollback()
        _end(conn, request, "failed", "cv.error.unexpected", now=now)
        return True
    with conn:
        finish_request(conn, request.id, "done", at=now, result_cv_id=result)
    return True


def _end(
    conn: sqlite3.Connection,
    request: AiRequest,
    status: Status,
    key: str,
    *,
    now: datetime,
) -> None:
    """Finish a request that made nothing; a failed import's PDF goes with it."""
    with conn:
        finish_request(conn, request.id, status, at=now, error=key)
        if request.kind == "cv_import":
            drop_pdfs(conn, request.profile_id)  # an upload starts again from scratch
        if request.kind == "cv_render" and request.tailored_id is not None:
            _render_failed(conn, request.profile_id, request.tailored_id, now=now)
    if request.kind == "cv_import":
        checkpoint_wal(conn)


def _import(
    conn: sqlite3.Connection, reader: Reader, request: AiRequest, *, now: datetime
) -> int:
    data = request_input(conn, request.id)
    if data is None:
        raise _Failed("cv.error.unreadable")
    try:
        text = pdf_text(data)
    except PdfRefused as refused:
        raise _Failed(refused.key) from refused
    answer = _called(conn, reader, request, now=now, call=lambda: reader.read_cv(text))
    with conn:
        return save_draft(
            conn,
            request.profile_id,
            language=answer.language,
            origin="import",
            cv=answer.cv,
            contact=answer.contact,
            unsure=answer.unsure,
            at=now,
        )


def _translate(
    conn: sqlite3.Connection, reader: Reader, request: AiRequest, *, now: datetime
) -> int:
    source = (
        get_cv(conn, request.profile_id, request.source_cv_id)
        if request.source_cv_id is not None
        else None
    )
    if source is None or source.status != "approved":
        raise _Failed("cv.error.source_gone")
    to: Literal["hu", "en"] = "en" if source.language == "hu" else "hu"
    # Only the CV body goes to the AI, so the contact details must not be in it.
    if contact_in_body(source.cv, source.contact):
        raise _Failed("cv.error.contact_in_body")
    cv = _called(
        conn,
        reader,
        request,
        now=now,
        call=lambda: reader.translate_cv(source.cv, to=to),
    )
    with conn:
        return save_draft(
            conn,
            request.profile_id,
            language=to,
            origin="translation",
            cv=cv,
            contact=source.contact,
            unsure=changed_words(source.cv, cv),
            at=now,
        )


# The CV draft proposes at most this many jobs in My searches (the design, call 6).
MAX_DRAFT_JOBS = 5


def _job_field(job_type: str, title: str) -> str | None:
    """The job list's field for an ad: of the first entry its job type names, else its
    title (CV section sets key on it)."""
    for text in (job_type, title):
        found = match_text(text) if text else []
        if found:
            return found[0].field
    return None


def _filters_draft(
    conn: sqlite3.Connection, reader: Reader, request: AiRequest, *, now: datetime
) -> None:
    """Fill an empty account's filter form in from its approved CV. A failed call
    leaves the account empty, with no form. An account that is no longer empty (the
    person saved the form meanwhile) is left as it is."""
    if get_form(conn, request.profile_id)[1] != "empty":
        return
    source = (
        get_cv(conn, request.profile_id, request.source_cv_id)
        if request.source_cv_id is not None
        else None
    )
    if source is None or source.status != "approved":
        raise _Failed("cv.error.source_gone")
    suggestion = _called(
        conn, reader, request, now=now, call=lambda: reader.suggest_filters(source.cv)
    )
    form = draft_form(
        source.cv, source.contact, suggestion, now.date(), source.language
    )
    # The AI's job types (already paid for) become picked jobs in My searches.
    jobs = jobs_for(suggestion.job_types, MAX_DRAFT_JOBS)
    with conn:
        # The call took a while; look again, a save by hand wins.
        if get_form(conn, request.profile_id)[1] == "empty":
            save_form(conn, request.profile_id, form, "filled")
            if not picked_jobs(conn, request.profile_id):
                set_jobs(conn, request.profile_id, jobs)


class _Texts(BaseModel):
    texts: list[list[str]]


def _mirror(
    conn: sqlite3.Connection, reader: Reader, request: AiRequest, *, now: datetime
) -> int:
    """Translate an approved CV's changed fields into the other language's approved
    CV. A field changed there since the edit (it no longer holds `was`) is skipped:
    the later edit wins."""
    source = (
        get_cv(conn, request.profile_id, request.source_cv_id)
        if request.source_cv_id is not None
        else None
    )
    target = mirror_target(conn, request.profile_id, source) if source else None
    raw = request_input(conn, request.id)
    if source is None or target is None or raw is None:
        raise _Failed("cv.error.source_gone")
    changes = [Change(**c) for c in json.loads(raw)]
    texts: list[list[str]] = []
    words: list[Change] = []
    for change in changes:
        if isinstance(change.value, str | list) and change.value:
            words.append(change)
            texts.append(
                [change.value] if isinstance(change.value, str) else change.value
            )
    # Only these lines go to the AI, so the contact details must not be in them.
    if contact_in_body(_Texts(texts=texts), source.contact):
        raise _Failed("cv.error.mirror_contact")
    to: Literal["hu", "en"] = target.language
    translated = (
        _called(
            conn,
            reader,
            request,
            now=now,
            call=lambda: reader.translate_texts(texts, to=to),
        )
        if texts
        else []
    )
    new = dict(zip([c.path for c in words], translated, strict=True))
    current = get_cv(conn, request.profile_id, target.id)
    if current is None:
        raise _Failed("cv.error.source_gone")
    cv = current.cv
    moved = False
    for change in changes:
        try:
            where = item_path(change.path)
            # Only the fields the change knew: one queued before a copied field
            # existed (projects' url, 2026-11-11) still finds its item.
            if (
                change.item is not None
                and where is not None
                and {
                    k: v
                    for k, v in copied_fields(cv, where).items()
                    if k in change.item
                }
                != change.item
            ):
                moved = True  # another item sits at this path now
                continue
            if get_at(cv, change.path) != change.was:
                continue  # edited since: the later edit wins
            if change.path in new:
                lines = new[change.path]
                value = lines[0] if isinstance(change.value, str) else lines
            else:
                value = change.value  # cleared: nothing to translate
            cv = set_at(cv, change.path, value)
        except BadPath:
            moved = True  # the item is gone
            continue
    with conn:
        replace_body(conn, current, cv)
    if moved:
        raise _Failed("cv.error.mirror_moved")
    return target.id


def _tailor(
    conn: sqlite3.Connection,
    tailor: TailorLike,
    request: AiRequest,
    style: Style,
    *,
    now: datetime,
) -> None:
    row = conn.execute(
        "SELECT posting_id, swipe, applied_at FROM decisions"
        " WHERE id = ? AND profile_id = ?",
        (request.decision_id, request.profile_id),
    ).fetchone()
    if row is None:
        raise _Cancelled
    if row["applied_at"]:  # the CV it was applied with is kept as it was
        raise _Failed("cv.error.already_sent")
    if row["swipe"] != "like":
        raise _Failed("cv.error.not_liked")
    posting_id = row["posting_id"]
    if not job_live(
        conn, posting_id, now=now
    ):  # expire() would delete it within the hour
        raise _Failed("cv.error.ad_gone")
    ads = postings_with_ad(conn, [posting_id])
    ad_text = ads[0]["detail_text"] if ads else None
    title = conn.execute(
        "SELECT title FROM postings WHERE id = ?", (posting_id,)
    ).fetchone()["title"]
    facts = latest_facts(conn, posting_id)
    key = ad_problem(ad_text, facts)
    if key is not None:
        raise _Failed(key)
    assert ad_text is not None and facts is not None
    language = cv_language(ad_text)
    stored_master = approved_cv(conn, request.profile_id, language)
    if stored_master is None:
        raise _Failed(f"cv.error.no_master_{language}")
    master, contact = stored_master.cv, stored_master.contact
    # Only the CV body goes to the AI, so the contact details must not be in it.
    if contact_in_body(master, contact):
        raise _Failed("cv.error.contact_in_body")
    sections = section_set_for(
        style, facts.role_family, _job_field(facts.job_type, title)
    )

    def attempt(last: list[str]) -> tuple[TailoredCV, bytes, int, list[str]]:
        return _attempt(
            conn,
            tailor,
            request,
            style,
            master=master,
            contact=contact,
            ad_text=ad_text,
            title=title,
            language=language,
            sections=sections,
            last=last,
            now=now,
        )

    cv, pdf, pages, problems = attempt([])
    if problems:  # one retry, told what was wrong
        cv, pdf, pages, problems = attempt(problems)
    # Asked for once, never stored: the headline can't be edited on the check screen,
    # and a stored problem would block approval.
    problems = [p for p in problems if not p.startswith(_HEADLINE_LANGUAGE)]

    try:
        with conn:
            now_row = conn.execute(
                "SELECT applied_at FROM decisions WHERE id = ?", (request.decision_id,)
            ).fetchone()
            if now_row is None:
                raise _Cancelled
            if now_row["applied_at"]:  # applied while the AI wrote: keep the sent CV
                raise _Failed("cv.error.already_sent")
            assert request.decision_id is not None
            tailored_id = save_tailored(
                conn,
                request.profile_id,
                request.decision_id,
                master_cv_id=stored_master.id,
                language=language,
                section_set=sections.name,
                cv=cv,
                problems=problems,
                pdf=pdf,
                pages=pages,
                at=now,
            )
            # "Approve CVs automatically" (2026-12-14): `problems` holds every red mark,
            # rule problem and a too-long PDF, so none means only yellow marks are left.
            if not problems and auto_approve(conn, request.profile_id):
                set_status(conn, tailored_id, "approved", at=now)
                log.info("CV %d approved automatically", tailored_id)
    except sqlite3.IntegrityError as error:
        raise _Cancelled from error
    checkpoint_wal(conn)  # the replaced draft's PDF leaves no copy in the WAL


def _attempt(
    conn: sqlite3.Connection,
    tailor: TailorLike,
    request: AiRequest,
    style: Style,
    *,
    master: MasterCV,
    contact: Contact,
    ad_text: str,
    title: str,
    language: Literal["hu", "en"],
    sections: SectionSet,
    last: list[str],
    now: datetime,
) -> tuple[TailoredCV, bytes, int, list[str]]:
    """One try: ask, build, check, draw. The problems are what is still wrong."""
    answer = _called(
        conn,
        tailor,
        request,
        now=now,
        call=lambda: tailor.tailor_cv(
            master,
            # The page text has no title; without it the AI guessed the headline.
            f"Title: {title}\n{ad_text}",
            language=language,
            sections=sections,
            problems=last,
            banned=style.banned_phrases,
        ),
    )
    cv, problems = build_tailored(answer, master)
    problems += rule_problems(cv, language=language, style=style, contact=contact)
    if language == "hu" and looks_english(cv.headline):
        problems.append(f"{_HEADLINE_LANGUAGE}: write the headline in Hungarian")
    for mark in tailor_marks(cv, master, style, ad_names=ad_names(ad_text)):
        if mark.zone == "red":
            kind = mark.reason.removeprefix("cv.mark.")
            problems.append(f"cv.problem.{kind}: {mark.path}: {mark.detail}")
    pdf, pages = _draw(
        cv,
        contact,
        language=language,
        sections=sections,
        photo=photo_of(conn, request.profile_id),
        headline=_headline(conn, request.decision_id, cv.headline),
    )
    if pages > sections.max_pages:
        problems.append(f"cv.problem.too_long: {pages} pages")
    return cv, pdf, pages, problems


def _draw(
    cv: TailoredCV,
    contact: Contact,
    *,
    language: str,
    sections: SectionSet,
    photo: bytes | None,
    headline: str,
) -> tuple[bytes, int]:
    """The PDF with the account's photo; a photo Typst can't read is left out."""
    try:
        return render_pdf(
            cv,
            contact,
            language=language,
            sections=sections,
            photo=photo,
            headline=headline,
        )
    except typst.TypstError:
        if photo is None:
            raise
        log.warning("photo unreadable, CV made without it")
    return render_pdf(
        cv, contact, language=language, sections=sections, headline=headline
    )


_HEADLINE_LANGUAGE = "cv.problem.headline_language"


def _headline(conn: sqlite3.Connection, decision_id: int | None, written: str) -> str:
    """The line under the name: the AI's, in the CV's language; without one, the liked
    ad's title, shortened; "" when there is neither."""
    row = conn.execute(
        "SELECT p.title FROM decisions d JOIN postings p ON p.id = d.posting_id"
        " WHERE d.id = ?",
        (decision_id,),
    ).fetchone()
    return headline_for(written, row["title"] if row else "")


_RENDER_FAILED = "cv.problem.render_failed"


def _render_failed(
    conn: sqlite3.Connection, profile_id: int, tailored_id: int, *, now: datetime
) -> None:
    """A render that did not finish: the CV is a draft again, so it can be edited."""
    stored = get_tailored(conn, profile_id, tailored_id)
    if stored is None or stored.status != "rendering":
        return
    problems = [p for p in stored.problems if p != _RENDER_FAILED] + [_RENDER_FAILED]
    set_status(conn, tailored_id, "draft", at=now, problems=problems)


def reset_stale_renders(conn: sqlite3.Connection, *, at: datetime) -> int:
    """`rendering` rows with no queued or running request go back to draft."""
    rows = conn.execute(
        "SELECT id, profile_id FROM tailored_cvs WHERE status = 'rendering'"
        " AND id NOT IN (SELECT tailored_id FROM ai_requests WHERE kind = 'cv_render'"
        " AND status IN ('queued', 'running') AND tailored_id IS NOT NULL)"
    ).fetchall()
    for row in rows:
        _render_failed(conn, row["profile_id"], row["id"], now=at)
    return len(rows)


def _render(
    conn: sqlite3.Connection, request: AiRequest, style: Style, *, now: datetime
) -> None:
    stored = (
        get_tailored(conn, request.profile_id, request.tailored_id)
        if request.tailored_id is not None
        else None
    )
    if stored is None or stored.status != "rendering":
        raise _Failed("cv.error.source_gone")
    master = (
        get_cv(conn, request.profile_id, stored.master_cv_id)
        if (stored.master_cv_id is not None)
        else None
    )
    if master is None or master.status != "approved":
        master = approved_cv(conn, request.profile_id, stored.language)
    if master is None:
        raise _Failed(f"cv.error.no_master_{stored.language}")
    sections = next(
        (s for s in style.section_sets if s.name == stored.section_set),
        section_set_for(style, None),
    )
    pdf, pages = _draw(
        stored.cv,
        master.contact,
        language=stored.language,
        sections=sections,
        photo=photo_of(conn, request.profile_id),
        headline=_headline(conn, stored.decision_id, stored.cv.headline),
    )
    with conn:
        if pages <= sections.max_pages:
            set_status(
                conn, stored.id, "approved", at=now, problems=[], pdf=pdf, pages=pages
            )
        else:
            set_status(
                conn,
                stored.id,
                "draft",
                at=now,
                problems=[f"cv.problem.too_long: {pages} pages"],
                clear_pdf=True,
            )
    checkpoint_wal(conn)


def _called[T](
    conn: sqlite3.Connection,
    reader: _Model,
    request: AiRequest,
    *,
    now: datetime,
    call: Callable[[], tuple[T, Usage]],
) -> T:
    """Run one AI call and log it in ai_calls, whatever it answered."""
    version = {
        "cv_import": CV_IMPORT_VERSION,
        "cv_tailor": CV_TAILOR_VERSION,
        "cv_mirror": CV_MIRROR_VERSION,
        "filters_draft": FILTERS_DRAFT_VERSION,
    }.get(request.kind, CV_TRANSLATE_VERSION)
    try:
        result, usage = call()
    except CvInvalid as invalid:
        _log_call(conn, reader, request, version, "invalid", invalid.usage, now)
        log.warning("request #%d: %s", request.id, invalid.reason)
        raise _Failed("cv.error.ai_invalid") from invalid
    except ExtractorUnavailable as down:
        _log_call(
            conn, reader, request, version, "error", Usage(0, 0), now, down.reason
        )
        log.warning("request #%d: AI unavailable: %s", request.id, down.reason)
        raise _Failed("cv.error.ai_down") from down
    _log_call(conn, reader, request, version, "ok", usage, now)
    return result


def _read_added(
    conn: sqlite3.Connection,
    facts_for: FactsFor,
    heading: HeadingReader,
    request: AiRequest,
    *,
    now: datetime,
) -> None:
    """A hand-added job: its title and company (unless already set), then its facts.

    Each part is kept as it comes; a part that fails fails the request (Try again), and
    a title the AI couldn't read becomes `fallback_title()` of the paste, if any.
    """
    posting_id, text = _still_added(conn, request)
    row = conn.execute(
        "SELECT title, title_edited FROM postings WHERE id = ?", (posting_id,)
    ).fetchone()
    title = row["title"]
    ok = True
    if not row["title_edited"]:
        down = False
        try:
            read = _attempts(
                conn,
                heading,
                request,
                HEADING_VERSION,
                now,
                lambda: heading.read_heading(text),
            )
        except _AiDown:
            read, down = None, True
        if read is None:
            ok = False
            title = fallback_title(text) or ""
            company = None
        else:
            title, company = read.title, read.company
        with conn:  # never over a title the author typed, even one typed meanwhile
            conn.execute(
                "UPDATE postings SET title = ?, company = ? WHERE id = ? AND title_edited = 0",
                (title, company, posting_id),
            )
        if down:  # the facts call would fail the same way, and could still cost
            raise _Failed("added.error.unread")
        _still_added(conn, request)  # removed meanwhile: don't pay for its facts
    extractor = facts_for(families_read(conn))
    stored = latest_extraction(conn, posting_id)
    if stored is not None and stored["prompt_version"] == extractor.prompt_version:
        # Try again after a failed title: these facts are already read, keep them.
        facts: Facts | None = Facts.model_validate_json(stored["facts"])
    else:
        try:
            facts = _attempts(
                conn,
                extractor,
                request,
                extractor.prompt_version,
                now,
                lambda: extractor.extract(AdInput(title=title, text=text)),
            )
        except _AiDown:
            facts = None
        if facts is not None:
            try:
                with conn:
                    save_extraction(
                        conn,
                        posting_id,
                        model=extractor.model,
                        prompt_version=extractor.prompt_version,
                        facts=facts,
                        error=None,
                        created_at=now,
                    )
            except sqlite3.IntegrityError:
                _still_added(conn, request)  # removed mid-read: a cancel
                raise
    if not ok or facts is None:
        raise _Failed("added.error.unread")


def _still_added(conn: sqlite3.Connection, request: AiRequest) -> tuple[int, str]:
    """(posting id, pasted text) of the request's added job; cancelled once removed."""
    if (
        request.decision_id is None
        or (found := added_text(conn, request.decision_id)) is None
    ):
        raise _Cancelled
    return found


def _name_unread(conn: sqlite3.Connection, request: AiRequest) -> None:
    """Over the cap no read starts: the paste's first line still names the row."""
    try:
        posting_id, text = _still_added(conn, request)
    except _Cancelled:
        return
    if title := fallback_title(text):
        with conn:
            conn.execute(
                "UPDATE postings SET title = ? WHERE id = ? AND title = ''"
                " AND title_edited = 0",
                (title, posting_id),
            )


def _attempts[T](
    conn: sqlite3.Connection,
    model: _Model,
    request: AiRequest,
    version: str,
    now: datetime,
    call: Callable[[], tuple[T, Usage]],
) -> T | None:
    """One small read, an invalid answer retried as enrich does; None if it failed.

    Raises `_AiDown` when the AI can't be reached, so the caller skips its next call.
    """
    for _ in range(EXTRACT_ATTEMPTS):
        try:
            result, usage = call()
        except ExtractionInvalid as invalid:
            _log_call(conn, model, request, version, "invalid", invalid.usage, now)
            log.warning("request #%d: %s", request.id, invalid.reason)
            continue
        except ExtractorUnavailable as down:
            _log_call(
                conn, model, request, version, "error", Usage(0, 0), now, down.reason
            )
            log.warning("request #%d: AI unavailable: %s", request.id, down.reason)
            raise _AiDown from down
        _log_call(conn, model, request, version, "ok", usage, now)
        return result
    return None


def _log_call(
    conn: sqlite3.Connection,
    reader: _Model,
    request: AiRequest,
    version: str,
    outcome: str,
    usage: Usage,
    now: datetime,
    error: str | None = None,
) -> None:
    with conn:
        log_ai_call(
            conn,
            run_id=None,
            posting_id=None,
            purpose=request.kind,
            model=reader.model,
            prompt_version=version,
            outcome=outcome,
            usage=usage,
            at=now,
            error=error,
            profile_id=request.profile_id,
        )


def run_worker(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    once: bool,
    reader: Reader,
    tailor: TailorLike,
    style: Style,
    facts_for: FactsFor | None = None,
    heading: HeadingReader | None = None,
    free_tailor: TailorLike | None = None,
    briefs: BriefWriter | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] | None = None,
) -> int:
    """Work the queue; `once` stops when it is empty. SIGTERM stops between requests.
    `clock` is for tests: dated test data must not expire as the real days pass."""
    now = clock or _now
    stopping = False

    def stop(signum: int, frame: object) -> None:
        nonlocal stopping
        stopping = True

    if not once:
        signal.signal(signal.SIGTERM, stop)
    with conn:
        stale = fail_stale(conn, at=now())
        reset_stale_renders(conn, at=now())
    if stale:
        log.warning("marked %d request(s) left running as failed", stale)
    _expire(conn, now())
    resend_refused(conn, settings, now=now())
    last_expiry = now()
    while not stopping:
        if process_next(
            conn,
            reader,
            settings,
            now=now(),
            tailor=tailor,
            style=style,
            facts_for=facts_for,
            heading=heading,
            free_tailor=free_tailor,
        ):
            continue
        # Nothing queued: the applied jobs' short texts, one between two looks.
        if briefs is not None and briefs.write_next(
            conn, settings.free_cv_logins, now=now()
        ):
            continue
        if once:
            break
        if now() - last_expiry >= timedelta(hours=1):
            _expire(conn, now())
            resend_refused(conn, settings, now=now())
            last_expiry = now()
        sleep(settings.worker_poll_seconds)
    return 0


def resend_refused(
    conn: sqlite3.Connection, settings: Settings, *, now: datetime
) -> int:
    """Send again what the daily limit refused on an earlier day: the mirrors (with
    every other unsent one, as Retry does) and a filters draft while the form is still
    empty. An account whose spend today leaves no room waits. How many were queued."""
    sent = 0
    with conn:
        for refused in limit_refusals(conn, before=now.date()):
            pid = refused.profile_id
            limit = daily_limit_of(conn, pid, default=settings.ai_daily_limit_usd)
            if (
                account_spend_usd(conn, pid, now=now) + expected_usd(refused.kind)
                > limit
            ):
                continue
            if refused.kind == "cv_mirror":
                sent += resend_mirrors(conn, pid, at=now)
            elif (
                get_form(conn, pid)[1] == "empty"
                and open_request(conn, pid, "filters_draft") is None
            ):
                queue_request(
                    conn,
                    pid,
                    "filters_draft",
                    at=now,
                    source_cv_id=refused.source_cv_id,
                )
                sent += 1
    if sent:
        log.info("sent %d request(s) refused by the daily limit again", sent)
    return sent


def _expire(conn: sqlite3.Connection, now: datetime) -> None:
    """Delete tailored CVs that are old, or whose job closed or went unseen, and
    added jobs whose like was undone."""
    with conn:
        gone = expire(conn, now=now)
        orphans = drop_orphans(conn)
    if gone:
        log.info("expired %d tailored CV(s)", gone)
    if orphans:
        log.info("dropped %d added job(s) no longer saved", orphans)
    if gone or orphans:
        checkpoint_wal(conn)


def _now() -> datetime:
    return datetime.now().astimezone()
