"""A tailored CV on the phone: the stage of each liked job, for Saved and the API.

The web app only queues requests and reads stored CVs; the worker writes and renders them.
"""

import re
import sqlite3
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from job_finder.cv.links import display_url
from job_finder.cv.style import SectionSet, Style, section_set_for
from job_finder.cv.tailor_checks import (
    Mark,
    ad_names,
    blocking,
    rule_problems,
    tailor_marks,
)
from job_finder.cv.tailored import TailoredCV
from job_finder.db.cv import approved_cv
from job_finder.db.decisions import TITLE_EN
from job_finder.db.postings import postings_with_ad
from job_finder.db.requests import AiRequest, worker_spend_usd
from job_finder.db.tailored import StoredTailored
from job_finder.web.cv import COUNTS, first_text, level_text
from job_finder.web.display import dollars, saved_title
from job_finder.web.strings import t, tn

Stage = Literal[
    "none",
    "queued",
    "working",
    "failed",
    "refused",
    "draft",
    "rendering",
    "approved",
    "sent",
]

# Every error key the worker can write (ai_requests.error), spelled out so the strings
# tests see each one in use.
ERROR_KEYS = (
    "cv.error.ad_gone",
    "cv.error.ad_short",
    "cv.error.ad_unread",
    "cv.error.ad_vague",
    "cv.error.no_master_hu",
    "cv.error.no_master_en",
    "cv.error.contact_in_body",
    "cv.error.not_liked",
    "cv.error.source_gone",
    "cv.error.cap",
    "cv.error.daily_limit",
    "cv.error.ai_down",
    "cv.error.ai_invalid",
    "cv.error.unexpected",
    "cv.error.restarted",
    "cv.error.busy",
    "cv.error.already_sent",
    "cv.error.not_ready",
)


class TailoredStateOut(BaseModel):
    decision_id: int
    stage: Stage
    error: str | None  # a strings key: cv.error.*
    tailored_id: int | None


def tailored_stage(
    request: AiRequest | None, stored: StoredTailored | None, *, decision_id: int = 0
) -> TailoredStateOut:
    """Where a liked job's CV is. An open request wins, then the stored CV, then how
    the last request ended (an older finished request never hides a stored CV)."""
    if request is not None and request.status in ("queued", "running"):
        stage: Stage = "queued" if request.status == "queued" else "working"
        return _out(request, stored, stage, None, decision_id)
    if stored is not None:
        return _out(request, stored, stored.status, None, decision_id)
    if request is not None and request.status in ("failed", "refused"):
        return _out(request, stored, request.status, request.error, decision_id)
    return _out(request, stored, "none", None, decision_id)


def _out(
    request: AiRequest | None,
    stored: StoredTailored | None,
    stage: Stage,
    error: str | None,
    decision_id: int,
) -> TailoredStateOut:
    found = request.decision_id if request else stored.decision_id if stored else None
    return TailoredStateOut(
        decision_id=found if found is not None else decision_id,
        stage=stage,
        error=error,
        tailored_id=stored.id if stored else None,
    )


def error_text(
    conn: sqlite3.Connection, error: str | None, *, cap: float, now: datetime
) -> str:
    """Why a CV failed, in plain words; the cap's text names the month's spend."""
    if error == "cv.error.cap":
        spent = worker_spend_usd(conn, now=now)
        return t(error, cap=dollars(cap), spent=dollars(spent))
    if error not in ERROR_KEYS:  # a value this version does not know: never a 500
        error = "cv.error.unexpected"
    return t(error)


class SavedCv(BaseModel):
    """What the Saved row says about its CV."""

    stage: Stage
    text: str | None  # why it failed, for failed and refused
    tailored_id: int | None
    pdf_name: str | None  # the file's name, only for an approved CV (the app's picker)
    pdf_size: int | None  # its bytes, likewise (the picker must report a file's size)
    approved_at: str | None  # ISO time, likewise: the picker's "modified" (a site's
    # upload script may refuse a file without one, as profession.hu's did)


def saved_cv(
    state: TailoredStateOut,
    conn: sqlite3.Connection,
    *,
    cap: float,
    now: datetime,
    title: str | None,
    company: str | None,
    pdf_size: int | None,
    approved_at: str | None,
) -> SavedCv:
    text = None
    if state.stage in ("failed", "refused"):
        text = error_text(conn, state.error, cap=cap, now=now)
    approved = state.stage == "approved"
    return SavedCv(
        stage=state.stage,
        text=text,
        tailored_id=state.tailored_id,
        pdf_name=pdf_filename(title, company) if approved else None,
        pdf_size=pdf_size if approved else None,
        approved_at=approved_at if approved else None,
    )


# ---- The check screen --------------------------------------------------------------

# Every key the checks write, spelled out so the strings tests see each one in use.
PROBLEM_KEYS = (
    "cv.problem.banned",
    "cv.problem.language",
    "cv.problem.voice",
    "cv.problem.garbled",
    "cv.problem.contact",
    "cv.problem.no_summary",
    "cv.problem.too_long",
    "cv.problem.render_failed",
    "cv.problem.master_gone",
    "cv.problem.new_claim",
    "cv.problem.no_source",
)
MARK_KEYS = (
    "cv.mark.new_claim",
    "cv.mark.no_source",
    "cv.mark.broader_name",
    "cv.mark.raised_level",
    "cv.mark.stretch",
    "cv.mark.doubled",
)
MASTER_GONE = "cv.problem.master_gone"
# The worker's own problems: they go only when a new render replaces them, so they
# are shown but do not block "Approve" (that is how the render is tried again).
_RENDER_PROBLEMS = ("cv.problem.too_long", "cv.problem.render_failed")
# What the live checks (and the marks) say again on every read.
_LIVE_PROBLEMS = (
    "cv.problem.banned",
    "cv.problem.language",
    "cv.problem.voice",
    "cv.problem.garbled",
    "cv.problem.contact",
    "cv.problem.no_summary",
    "cv.problem.new_claim",
    "cv.problem.no_source",
)


class MarkOut(BaseModel):
    path: str
    zone: Literal["red", "yellow"]
    reason: str  # a strings key: cv.mark.*
    text: str
    detail: str
    confirmed: bool


class TailoredOut(BaseModel):
    id: int
    decision_id: int
    status: str
    language: Literal["hu", "en"]
    section_set: str
    cv: TailoredCV
    marks: list[MarkOut]
    problems: list[str]  # "<strings key>[: detail]"
    problem_texts: list[str]
    confirmed: list[str]
    can_approve: bool
    pages: int | None
    max_pages: int
    title: str
    company: str | None
    url: str


@dataclass(frozen=True)
class Checked:
    stored: StoredTailored
    out: TailoredOut
    marks: list[Mark]
    sections: SectionSet


_PATH = re.compile(r"(\w+)(?:\[(\d+)\])?(?:\.(\w+))?(?:\[(\d+)\])?")
_PAGES = re.compile(r"(\d+) pages")


def place_text(cv: TailoredCV, path: str) -> str:
    """Where in the CV a path points, in plain words: "experience[0].bullets[1]" →
    "Experience, Rendszergazda, line 2"; anything else as it is."""
    match = _PATH.fullmatch(path)
    if match is None:
        return path
    name, index, _, line = match.groups()
    if name == "summary":
        return t("cv.section.goal")
    if name not in ("experience", "projects", "skills"):
        return path
    parts = [t(f"cv.section.{name}")]
    items = getattr(cv, name)
    if index is not None and int(index) < len(items):
        item = items[int(index)]
        parts.append(item.title if name == "experience" else item.name)
    if line is not None:
        parts.append(t("cv.tailored.line", n=int(line) + 1))
    return ", ".join(parts)


def problem_text(problem: str, cv: TailoredCV) -> str:
    """A stored "<key>: <detail>" in plain words (a key we don't know is shown as is):
    a path in the detail names the place, "3 pages" is said in the app's language."""
    key, _, detail = problem.partition(": ")
    if key not in PROBLEM_KEYS:
        return problem
    if pages := _PAGES.fullmatch(detail):
        detail = tn("cv.tailored.pages", int(pages[1]))
    elif key != "cv.problem.banned":  # its detail is the phrase itself
        path, separator, rest = detail.partition(": ")
        detail = f"{place_text(cv, path)}{separator}{rest}"
    return t("cv.tailored.detail", text=t(key), detail=detail) if detail else t(key)


def sections_of(style: Style, stored: StoredTailored) -> SectionSet:
    return next(
        (s for s in style.section_sets if s.name == stored.section_set),
        section_set_for(style, None),
    )


def check(conn: sqlite3.Connection, stored: StoredTailored, style: Style) -> Checked:
    """The CV with its marks and problems, computed now against the current master CV."""
    master = approved_cv(conn, stored.profile_id, stored.language)
    job = conn.execute(
        "SELECT p.id AS posting_id, p.title, p.company, p.url,"
        f" p.owner_id IS NOT NULL AS added, {TITLE_EN} FROM decisions d"
        " JOIN postings p ON p.id = d.posting_id WHERE d.id = ?",
        (stored.decision_id,),
    ).fetchone()
    ad = postings_with_ad(conn, [job["posting_id"]])[0]["detail_text"] or ""
    marks: list[Mark] = []
    live: list[str] = []
    if master is None:
        live.append(MASTER_GONE)
    else:
        marks = tailor_marks(stored.cv, master.cv, style, ad_names=ad_names(ad))
        live = rule_problems(
            stored.cv, language=stored.language, style=style, contact=master.contact
        )
    # Kept: the stored problems the live checks don't say again. Not kept: the picks
    # build_tailored() dropped ("experience: no item 7"): nothing is left to fix, and
    # kept they would block "Approve" for good.
    kept = [
        p
        for p in stored.problems
        if p.partition(": ")[0] in PROBLEM_KEYS
        and p.partition(": ")[0] not in _LIVE_PROBLEMS
    ]
    shown = [*kept, *live]
    stops = [p for p in shown if p.partition(": ")[0] not in _RENDER_PROBLEMS]
    sections = sections_of(style, stored)
    out = TailoredOut(
        id=stored.id,
        decision_id=stored.decision_id,
        status=stored.status,
        language=stored.language,
        section_set=stored.section_set,
        cv=stored.cv,
        marks=[
            MarkOut(
                path=m.path,
                zone=m.zone,
                reason=m.reason,
                text=t(m.reason),
                detail=m.detail,
                confirmed=m.path in stored.confirmed,
            )
            for m in marks
        ],
        problems=shown,
        problem_texts=[problem_text(p, stored.cv) for p in shown],
        confirmed=stored.confirmed,
        can_approve=stored.status == "draft"
        and not blocking(marks, stored.confirmed, stops),
        pages=stored.pages,
        max_pages=sections.max_pages,
        title=saved_title(job) or "",
        company=job["company"],
        url=job["url"],
    )
    return Checked(stored, out, marks, sections)


def fresh_pdf(checked: Checked) -> bool:
    """A PDF of exactly this text (an edit clears it) that fits the page limit."""
    pages = checked.stored.pages
    return (
        checked.stored.has_pdf
        and pages is not None
        and pages <= checked.sections.max_pages
    )


# Each part of the file name at most this long: the picker shows about 40 characters.
NAME_PART_LIMIT = 40


def pdf_filename(title: str | None, company: str | None) -> str:
    """ "<job title> - <company>.pdf" in plain ASCII: the picker's name and the employer's.

    Accents are folded, quotes and slashes dropped, each part shortened to
    NAME_PART_LIMIT by shorten(); a missing part is left out, and with neither the
    file is "CV.pdf".
    """
    parts = [shorten(_ascii(p), NAME_PART_LIMIT) for p in (title, company) if p]
    stem = " - ".join(p for p in parts if p) or "CV"
    return stem.rstrip(".") + ".pdf"


def shorten(text: str, limit: int) -> str:
    """``text`` cut to at most ``limit`` characters, without cutting a word in half.

    - Not longer than ``limit``: returned as it is.
    - Longer: cut at the last space that keeps it within ``limit``; spaces and the
      marks `` ,-(`` left at the end go too ("IT Support, Helpdesk" → "IT Support").
    - One word longer than ``limit`` (no space to cut at): cut at ``limit``.
    """
    if len(text) <= limit:
        return text
    cut = text[: limit + 1].rfind(" ")  # a space just past the limit is a fine cut too
    short = text[:cut] if cut > 0 else text[:limit]
    return short.rstrip(" ,-(")


def _ascii(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    clean = "".join(c for c in folded if c.isprintable() and c not in '"\\/')
    return " ".join(clean.split())


# ---- The page: each section of the CV, in the set's order ------------------------


@dataclass(frozen=True)
class MarkView:
    path: str
    zone: str
    text: str
    detail: str
    kind: str  # the mark's strings key
    notes: list[str]  # what the author checks: "was: …", "for: …", "new: …"
    confirmed: bool


@dataclass(frozen=True)
class FieldView:
    path: str
    label: str
    kind: Literal["text", "area", "lines"]
    value: str | list[str]
    marks: list[MarkView]


@dataclass(frozen=True)
class ItemView:
    path: str  # "" for the summary
    head: str
    sub: str
    fields: list[FieldView]
    marks: list[MarkView]
    removable: bool


@dataclass(frozen=True)
class SectionView:
    name: str
    title: str
    items: list[ItemView]


def _span(start: str | None, end: str | None, current: bool = False) -> str:
    if not start and not end:
        return ""
    return f"{start or ''}–{'' if current else end or ''}"


def _join(*parts: str | None) -> str:
    return " · ".join(p for p in parts if p)


def tailored_sections(checked: Checked) -> tuple[list[SectionView], list[MarkView]]:
    """The sections to draw, and the marks that sit on no field."""
    cv = checked.stored.cv
    out = checked.out
    # A list, not a dict by path: one field can carry a red and a yellow mark.
    views = [
        MarkView(
            m.path,
            m.zone,
            m.text,
            m.detail,
            m.reason,
            _notes(m.reason, m.detail),
            m.confirmed,
        )
        for m in out.marks
    ]
    placed: set[str] = set()

    def marks_for(path: str, *, under: bool) -> list[MarkView]:
        found = [
            v
            for v in views
            if v.path == path or (under and v.path.startswith((path + "[", path + ".")))
        ]
        placed.update(v.path for v in found)
        return found

    def field(path: str, name: str, kind: str, value: str | list[str]) -> FieldView:
        return FieldView(
            path,
            t(f"cv.field.{name}"),
            kind,  # type: ignore[arg-type]
            value,
            marks_for(path, under=True),
        )

    def item(path: str, head: str, sub: str, fields: list[FieldView]) -> ItemView:
        return ItemView(
            path, head, sub, fields, marks_for(path, under=False), bool(path)
        )

    builders: dict[str, list[ItemView]] = {
        "summary": [
            ItemView(
                "",
                "",
                "",
                [
                    FieldView(
                        "summary",
                        t("cv.field.goal"),
                        "area",
                        cv.summary,
                        marks_for("summary", under=True),
                    )
                ],
                [],
                False,
            )
        ],
        "experience": [
            item(
                f"experience[{i}]",
                j.title,
                _join(j.employer, _span(j.start, j.end, j.current)),
                [field(f"experience[{i}].bullets", "tasks", "lines", j.bullets)],
            )
            for i, j in enumerate(cv.experience)
        ],
        "projects": [
            item(
                f"projects[{i}]",
                p.name,
                _join(", ".join(p.tools), _span(p.start, p.end)),
                [
                    field(
                        f"projects[{i}].description",
                        "description",
                        "area",
                        p.description,
                    )
                ],
            )
            for i, p in enumerate(cv.projects)
        ],
        "skills": [
            item(
                f"skills[{i}]",
                "",
                level_text(s.level),
                [field(f"skills[{i}].name", "name", "text", s.name)],
            )
            for i, s in enumerate(cv.skills)
        ],
        "education": [
            item(
                f"education[{i}]",
                e.school,
                _join(e.degree, e.field, _span(e.start, e.end)),
                [],
            )
            for i, e in enumerate(cv.education)
        ],
        "languages": [
            item(f"languages[{i}]", lang.language, lang.level or "", [])
            for i, lang in enumerate(cv.languages)
        ],
        "qualifications": [
            item(f"qualifications[{i}]", q.name, _join(q.issuer, q.year), [])
            for i, q in enumerate(cv.qualifications)
        ],
        "portfolio": [
            item(f"portfolio[{i}]", p.name, display_url(p.url), [])
            for i, p in enumerate(cv.portfolio)
        ],
    }
    titles = {"summary": "cv.section.goal"}
    sections = [
        SectionView(name, t(titles.get(name, f"cv.section.{name}")), builders[name])
        for name in checked.sections.sections
        if builders.get(name)
    ]
    other = [v for v in views if v.path not in placed]
    return sections, other


def section_alert(section: SectionView) -> Literal["blocked", "confirm"] | None:
    """What most needs a look in a closed section: a red mark beats an unconfirmed
    yellow one (on an item or a field)."""
    marks = [
        m
        for item in section.items
        for m in [*item.marks, *(m for f in item.fields for m in f.marks)]
        if not (m.zone == "yellow" and m.confirmed)
    ]
    if any(m.zone == "red" for m in marks):
        return "blocked"
    if any(m.zone == "yellow" for m in marks):
        return "confirm"
    return None


def section_line(section: SectionView) -> str:
    """A closed section's line: the summary's first text, else "3 jobs"."""
    if section.name in COUNTS:
        return tn(COUNTS[section.name], len(section.items))
    return first_text(f.value for item in section.items for f in item.fields)


def _notes(reason: str, detail: str) -> list[str]:
    """What a 🟡 mark shows the author, labelled for its kind."""
    if not detail:
        return []
    if reason == "cv.mark.stretch":
        return [t("cv.tailored.was", text=detail)]
    if reason == "cv.mark.doubled":
        return [detail]
    if reason == "cv.mark.raised_level":
        return [t("cv.tailored.new_words", text=detail)]
    if reason == "cv.mark.broader_name":
        new, separator, sources = detail.partition("; for: ")
        if separator:  # "new: SIEM; for: Splunk basics"
            return [
                t("cv.tailored.new_words", text=new.removeprefix("new: ")),
                t("cv.tailored.for_names", text=sources),
            ]
        return [t("cv.tailored.for_names", text=detail)]
    return []


# ---- The app's check screen: the same sections, as JSON ---------------------------


class MarkViewOut(BaseModel):
    path: str
    zone: str
    text: str
    detail: str
    kind: str
    notes: list[str]
    confirmed: bool


class TailoredFieldOut(BaseModel):
    path: str
    label: str
    kind: Literal["text", "area", "lines"]
    value: str | list[str]
    marks: list[MarkViewOut]


class TailoredItemOut(BaseModel):
    path: str
    head: str
    sub: str
    fields: list[TailoredFieldOut]
    marks: list[MarkViewOut]
    removable: bool


class TailoredSectionOut(BaseModel):
    name: str
    title: str
    items: list[TailoredItemOut]


class TailoredViewOut(BaseModel):
    out: TailoredOut
    sections: list[TailoredSectionOut]
    other: list[MarkViewOut]  # the marks that sit on no field


def tailored_view(checked: Checked) -> TailoredViewOut:
    sections, other = tailored_sections(checked)
    return TailoredViewOut(
        out=checked.out,
        sections=[TailoredSectionOut.model_validate(asdict(s)) for s in sections],
        other=[MarkViewOut.model_validate(asdict(m)) for m in other],
    )
