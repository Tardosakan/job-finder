"""The master CV on the phone: the JSON API's models and the page's view of a CV.

The web app only queues requests and edits stored CVs; reading a PDF and every AI
call happen in the worker.
"""

import re
import sqlite3
import types
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Literal, Union, get_args, get_origin

from pydantic import BaseModel

from job_finder.cv.checks import cv_flags
from job_finder.cv.model import Contact, MasterCV
from job_finder.db.cv import StoredCv, account_cvs
from job_finder.db.requests import AiRequest, Kind, latest_request, worker_spend_usd
from job_finder.web.strings import t

MAX_PDF_BYTES = 5 * 1024 * 1024
KINDS: tuple[Kind, ...] = ("cv_import", "cv_translate")

# Every key spelled out, so the strings tests see each one in use.
_WORKING = {"cv_import": "cv.working.import", "cv_translate": "cv.working.translate"}
_DONE = {"cv_import": "cv.done.import", "cv_translate": "cv.done.translate"}
LANGUAGES = {"hu": "cv.language_hu", "en": "cv.language_en"}
_SECTIONS = {
    "contact": "cv.section.contact",
    "goal": "cv.section.goal",
    "experience": "cv.section.experience",
    "education": "cv.section.education",
    "skills": "cv.section.skills",
    "languages": "cv.section.languages",
    "projects": "cv.section.projects",
    "qualifications": "cv.section.qualifications",
}
_FIELDS = {
    "name": "cv.field.name",
    "email": "cv.field.email",
    "phone": "cv.field.phone",
    "place": "cv.field.place",
    "links": "cv.field.links",
    "goal": "cv.field.goal",
    "title": "cv.field.title",
    "employer": "cv.field.employer",
    "start": "cv.field.start",
    "end": "cv.field.end",
    "current": "cv.field.current",
    "tasks": "cv.field.tasks",
    "achievements": "cv.field.achievements",
    "school": "cv.field.school",
    "degree": "cv.field.degree",
    "field": "cv.field.field",
    "level": "cv.field.level",
    "language": "cv.field.language",
    "description": "cv.field.description",
    "tools": "cv.field.tools",
    "issuer": "cv.field.issuer",
    "year": "cv.field.year",
}
# The keys checks.py, cv/pdf.py and the worker store (Flag.reason, ai_requests.error).
STORED_KEYS = (
    "cv.flag.unsure",
    "cv.flag.end_before_start",
    "cv.flag.future",
    "cv.flag.current_with_end",
    "cv.flag.no_end",
    "cv.flag.empty",
    "cv.flag.no_history",
    "cv.flag.contact_in_body",
    "cv.error.scanned",
    "cv.error.encrypted",
    "cv.error.unreadable",
    "cv.error.too_many_pages",
    "cv.error.ai_invalid",
    "cv.error.ai_down",
    "cv.error.restarted",
    "cv.error.source_gone",
    "cv.error.contact_in_body",
    "cv.error.fact_field",
    "cv.error.unexpected",
)


class ImportIn(BaseModel):
    filename: str
    pdf_base64: str


class FieldIn(BaseModel):
    path: str
    value: str | list[str] | None


class PathIn(BaseModel):
    path: str


class HighlightOut(BaseModel):
    path: str
    reason: str  # a strings key: cv.flag.*
    text: str


class CvOut(BaseModel):
    id: int
    language: Literal["hu", "en"]
    status: Literal["draft", "approved"]
    origin: Literal["import", "translation"]
    cv: MasterCV
    contact: Contact
    highlights: list[HighlightOut]


class RequestOut(BaseModel):
    id: int
    kind: Kind
    status: str
    open: bool
    message: str  # what the page says about it


class CvStateOut(BaseModel):
    requests: list[RequestOut]
    cvs: list[CvOut]


def highlights(stored: StoredCv, *, today: date) -> list[HighlightOut]:
    """The AI's unsure fields first, then what code finds odd."""
    found = [(path, "cv.flag.unsure") for path in stored.unsure]
    flags = cv_flags(stored.cv, today=today, contact=stored.contact)
    found += [(f.path, f.reason) for f in flags]
    return [HighlightOut(path=p, reason=r, text=t(r)) for p, r in found]


def cv_out(stored: StoredCv, *, today: date) -> CvOut:
    return CvOut(
        id=stored.id,
        language=stored.language,
        status=stored.status,
        origin=stored.origin,
        cv=stored.cv,
        contact=stored.contact,
        highlights=highlights(stored, today=today),
    )


def request_out(
    conn: sqlite3.Connection, request: AiRequest, *, cap: float, now: datetime
) -> RequestOut:
    if request.status in ("queued", "running"):
        message = t(_WORKING[request.kind])
    elif request.status == "done":
        message = t(_DONE[request.kind])
    elif request.error == "cv.error.cap":
        spent = worker_spend_usd(conn, now=now)
        message = t("cv.error.cap", cap=f"${cap:.2f}", spent=f"${spent:.2f}")
    else:
        message = t(request.error or "cv.error.ai_invalid")
    return RequestOut(
        id=request.id,
        kind=request.kind,
        status=request.status,
        open=request.status in ("queued", "running"),
        message=message,
    )


def cv_state(
    conn: sqlite3.Connection, profile_id: int, *, cap: float, now: datetime
) -> CvStateOut:
    requests = [latest_request(conn, profile_id, kind) for kind in KINDS]
    return CvStateOut(
        requests=[
            request_out(conn, r, cap=cap, now=now) for r in requests if r is not None
        ],
        cvs=[cv_out(s, today=now.date()) for s in account_cvs(conn, profile_id)],
    )


def me_line(state: CvStateOut) -> str:
    """The Master CV item's sub-line on Me."""
    if any(r.open for r in state.requests):
        return t("cv.me.working")
    if any(c.status == "draft" for c in state.cvs):
        return t("cv.me.draft")
    approved = [c.language.upper() for c in state.cvs if c.status == "approved"]
    if approved:
        return t("cv.me.approved", languages=", ".join(approved))
    return t("cv.me.none")


# ---- The page: every field of a CV as an editable input ------------------------


@dataclass(frozen=True)
class FieldView:
    path: str
    label: str
    kind: Literal["text", "lines", "check", "choice"]
    value: object
    choices: tuple[str, ...]  # for "choice": "" (none) first
    flag: str | None  # the highlight's text


@dataclass(frozen=True)
class ItemView:
    path: str  # e.g. experience[1]; "" for a section that is one record
    fields: list[FieldView]


@dataclass(frozen=True)
class SectionView:
    name: str
    title: str
    items: list[ItemView]
    removable: bool  # its items are list items
    flag: str | None  # a highlight on the whole section (e.g. no skills)


def cv_sections(stored: StoredCv, out: CvOut) -> list[SectionView]:
    flags = {h.path: h.text for h in out.highlights}
    contact = ItemView("", _fields(stored.contact, "contact.", flags))
    goal = FieldView(
        "goal", t(_FIELDS["goal"]), "text", stored.cv.goal, (), flags.get("goal")
    )
    sections = [
        SectionView("contact", t(_SECTIONS["contact"]), [contact], False, None),
        SectionView("goal", t(_SECTIONS["goal"]), [ItemView("", [goal])], False, None),
    ]
    for name in MasterCV.model_fields:
        value = getattr(stored.cv, name)
        if not isinstance(value, list):
            continue
        items = [
            ItemView(f"{name}[{i}]", _fields(item, f"{name}[{i}].", flags))
            for i, item in enumerate(value)
        ]
        sections.append(
            SectionView(name, t(_SECTIONS[name]), items, True, flags.get(name))
        )
    return sections


def _fields(model: BaseModel, prefix: str, flags: dict[str, str]) -> list[FieldView]:
    views = []
    for name, info in type(model).model_fields.items():
        value = getattr(model, name)
        choices: tuple[str, ...] = ()
        annotation = info.annotation
        if annotation is bool:
            kind = "check"
        elif isinstance(value, list):
            kind = "lines"
        elif literal := _literal(annotation):
            kind, choices = "choice", ("", *literal)
        else:
            kind = "text"
        path = prefix + name
        views.append(
            FieldView(
                path, t(f"cv.field.{name}"), kind, value, choices, flags.get(path)
            )
        )
    return views


def _literal(annotation: object) -> tuple[str, ...]:
    """The choices of a Literal (or Literal | None) annotation; () otherwise."""
    if get_origin(annotation) is Literal:
        return get_args(annotation)
    if get_origin(annotation) in (Union, types.UnionType):
        for arg in get_args(annotation):
            if get_origin(arg) is Literal:
                return get_args(arg)
    return ()


def bad_value_text(exc: Exception) -> str:
    """A BadPath's message in plain words: a strings key is looked up; a pydantic
    "where: message" names the field and says what is wrong."""
    message = str(exc)
    if message.startswith("cv.error."):
        return t(message)
    where, separator, reason = message.partition(": ")
    if not separator:
        return t("cv.error.bad_field")
    name = re.split(r"[.\[]", where.replace("]", ""))[-1]
    field = t(_FIELDS[name]) if name in _FIELDS else where
    if reason.startswith("Input should be a valid"):
        return t("cv.error.required", field=field)
    return t(
        "cv.error.bad_value", field=field, reason=reason.removeprefix("Value error, ")
    )


# ---- The app's Master CV screen: the same sections, as JSON -----------------------


class CvFieldOut(BaseModel):
    path: str
    label: str
    kind: Literal["text", "lines", "check", "choice"]
    value: bool | str | list[str] | None
    choices: list[str]
    flag: str | None


class CvItemOut(BaseModel):
    path: str
    fields: list[CvFieldOut]


class CvSectionOut(BaseModel):
    name: str
    title: str
    items: list[CvItemOut]
    removable: bool
    flag: str | None


class CvShownOut(BaseModel):
    id: int
    language: Literal["hu", "en"]
    status: Literal["draft", "approved"]
    sections: list[CvSectionOut]


class CvViewOut(BaseModel):
    state: CvStateOut
    cvs: list[CvShownOut]


def cv_shown(stored: StoredCv, out: CvOut) -> CvShownOut:
    return CvShownOut(
        id=out.id,
        language=out.language,
        status=out.status,
        sections=[
            CvSectionOut.model_validate(asdict(s)) for s in cv_sections(stored, out)
        ],
    )
