"""The master CV on the phone: the JSON API's models and the page's view of a CV.

The web app only queues requests and edits stored CVs; reading a PDF and every AI
call happen in the worker.
"""

import re
import sqlite3
import types
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Literal, Union, get_args, get_origin

from pydantic import BaseModel, Field

from job_finder.cv.checks import cv_flags
from job_finder.cv.links import display_url
from job_finder.cv.model import Contact, MasterCV
from job_finder.db.cv import StoredCv, account_cvs, mirror_blocked
from job_finder.db.requests import (
    DAILY_LIMIT,
    NO_RETRY,
    AiRequest,
    Kind,
    latest_request,
    open_request,
    worker_spend_usd,
)
from job_finder.db.requests import (
    unsent_mirrors as failed_mirrors,
)
from job_finder.web.display import dollars
from job_finder.web.strings import t, tn

MAX_PDF_BYTES = 5 * 1024 * 1024
KINDS: tuple[Kind, ...] = ("cv_import", "cv_translate", "cv_mirror")

# Every key spelled out, so the strings tests see each one in use.
_WORKING = {
    "cv_import": "cv.working.import",
    "cv_translate": "cv.working.translate",
    "cv_mirror": "cv.working.mirror",
}
_DONE = {
    "cv_import": "cv.done.import",
    "cv_translate": "cv.done.translate",
    "cv_mirror": "cv.done.mirror",
}
SKILL_LEVELS = {
    "basic": "cv.skill_level.basic",
    "intermediate": "cv.skill_level.intermediate",
    "advanced": "cv.skill_level.advanced",
    "expert": "cv.skill_level.expert",
}
# The validators' reasons (cv/model.py) in the person's language.
BAD_VALUES = {
    "a date is YYYY or YYYY-MM": "cv.error.bad.date",
    "a birth date is YYYY-MM-DD": "cv.error.bad.birth_date",
    "a link is a web address, without spaces": "cv.error.bad.link_spaces",
    "a link starts with https://, http:// or the address": "cv.error.bad.link_scheme",
    "a link names a site, e.g. example.hu/galeria": "cv.error.bad.link_site",
}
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
    "portfolio": "cv.section.portfolio",
}
_FIELDS = {
    "name": "cv.field.name",
    "email": "cv.field.email",
    "phone": "cv.field.phone",
    "place": "cv.field.place",
    "links": "cv.field.links",
    "birth_date": "cv.field.birth_date",
    "driving_licence": "cv.field.driving_licence",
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
    "url": "cv.field.url",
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
    "cv.error.mirror_contact",
    "cv.error.mirror_moved",
    "cv.mirror.draft_waiting",  # db.cv.mirror_blocked()
    "cv.mirror.misaligned",
)


class ImportIn(BaseModel):
    filename: str
    pdf_base64: str


class FieldIn(BaseModel):
    path: str
    value: str | list[str] | None


class FieldsIn(BaseModel):
    """Several fields of one CV (contact, summary), saved together or not at all."""

    values: dict[str, str | list[str] | None] = Field(min_length=1)


class PathIn(BaseModel):
    path: str


type ItemValue = str | list[str] | bool | None


class ItemIn(BaseModel):
    item: str  # e.g. experience[1]
    values: dict[str, ItemValue]  # field name → value; left-out fields stay


class AddIn(BaseModel):
    section: str  # a list section, e.g. skills
    values: dict[str, ItemValue]  # left-out fields are empty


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
    retry: bool = False  # a failed cv_mirror that Retry can send again


class CvStateOut(BaseModel):
    requests: list[RequestOut]
    cvs: list[CvOut]
    notes: list[str] = []  # why edits stay in one language (mirror_blocked())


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
    language = _mirror_language(conn, request)
    if request.status in ("queued", "running"):
        message = t(_WORKING[request.kind], language=language)
    elif request.status == "done":
        message = t(_DONE[request.kind], language=language)
    elif request.error == "cv.error.cap":
        spent = worker_spend_usd(conn, now=now)
        message = t("cv.error.cap", cap=dollars(cap), spent=dollars(spent))
    else:
        message = t(request.error or "cv.error.ai_invalid")
    return RequestOut(
        id=request.id,
        kind=request.kind,
        status=request.status,
        open=request.status in ("queued", "running"),
        message=message,
        retry=request.kind == "cv_mirror"
        and request.status in ("failed", "refused")
        and request.error not in NO_RETRY,
    )


def _mirror_language(conn: sqlite3.Connection, request: AiRequest) -> str:
    """The language a cv_mirror writes ("English"); "" for the other kinds."""
    if request.kind != "cv_mirror" or request.source_cv_id is None:
        return ""
    row = conn.execute(
        "SELECT language FROM master_cvs WHERE id = ?", (request.source_cv_id,)
    ).fetchone()
    if row is None:
        return ""
    return t(LANGUAGES["en" if row[0] == "hu" else "hu"])


def cv_state(
    conn: sqlite3.Connection, profile_id: int, *, cap: float, now: datetime
) -> CvStateOut:
    requests = [latest_request(conn, profile_id, kind) for kind in KINDS[:2]]
    requests.append(mirror_line(conn, profile_id))
    blocked = mirror_blocked(conn, profile_id)
    notes = []
    if blocked is not None:
        key, language = blocked
        notes.append(t(key, language=t(LANGUAGES[language]) if language else ""))
    return CvStateOut(
        notes=notes,
        requests=[
            request_out(conn, r, cap=cap, now=now) for r in requests if r is not None
        ],
        cvs=[cv_out(s, today=now.date()) for s in account_cvs(conn, profile_id)],
    )


def mirror_line(conn: sqlite3.Connection, profile_id: int) -> AiRequest | None:
    """The cv_mirror the page shows: one under way, else the newest failure Retry can
    still send, else the newest one when it failed for good. A landed one needs no line:
    the CV shows it."""
    under_way = open_request(conn, profile_id, "cv_mirror")
    if under_way is not None:
        return under_way
    unsent = unsent_mirrors(conn, profile_id)
    if unsent:
        return unsent[-1]
    latest = latest_request(conn, profile_id, "cv_mirror")
    return latest if latest and latest.status in ("failed", "refused") else None


def unsent_mirrors(conn: sqlite3.Connection, profile_id: int) -> list[AiRequest]:
    """Failed or refused mirrors Retry can send, oldest first."""
    return failed_mirrors(conn, profile_id, final=NO_RETRY)


def draft_note(conn: sqlite3.Connection, profile_id: int, state: str) -> str | None:
    """While the filter form is empty: how the fill-in from the CV is going."""
    if state != "empty":
        return None
    draft = latest_request(conn, profile_id, "filters_draft")
    if draft is None or draft.status == "done":
        return None
    if draft.status in ("queued", "running"):
        return t("filters.draft.working")
    if draft.error == DAILY_LIMIT:
        return t("filters.draft.limit")
    return t("filters.draft.failed")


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
    choice_labels: tuple[str, ...] = ()  # `choices` as the person reads them


@dataclass(frozen=True)
class ItemView:
    path: str  # e.g. experience[1]; "" for a section that is one record
    fields: list[FieldView]
    title: str = ""  # the short lines the app shows for a closed item
    subtitle: str = ""


@dataclass(frozen=True)
class SectionView:
    name: str
    title: str
    items: list[ItemView]
    removable: bool  # its items are list items
    flag: str | None  # a highlight on the whole section (e.g. no skills)
    blank: ItemView | None = None  # the empty fields + Add fills in (list sections)


def cv_sections(stored: StoredCv, out: CvOut) -> list[SectionView]:
    flags = {h.path: h.text for h in out.highlights}
    contact = ItemView(
        "", _fields(stored.contact, "contact.", flags), stored.contact.name
    )
    goal = FieldView(
        "goal", t(_FIELDS["goal"]), "text", stored.cv.goal, (), flags.get("goal")
    )
    first_line = (stored.cv.goal or "").strip().split("\n")[0]
    sections = [
        SectionView("contact", t(_SECTIONS["contact"]), [contact], False, None),
        SectionView(
            "goal",
            t(_SECTIONS["goal"]),
            [ItemView("", [goal], first_line)],
            False,
            None,
        ),
    ]
    for name, info in MasterCV.model_fields.items():
        value = getattr(stored.cv, name)
        if not isinstance(value, list):
            continue
        items = [
            ItemView(
                f"{name}[{i}]",
                _fields(item, f"{name}[{i}].", flags),
                *item_lines(name, item),
            )
            for i, item in enumerate(value)
        ]
        model = get_args(info.annotation)[0]
        empty = {
            field: []
            if get_origin(f.annotation) is list
            else (False if f.annotation is bool else None)
            for field, f in model.model_fields.items()
        }
        blank = ItemView("", _fields(model.model_construct(**empty), "", {}))
        sections.append(
            SectionView(name, t(_SECTIONS[name]), items, True, flags.get(name), blank)
        )
    return sections


# ---- The page's one-language view (iPhone design, Part 3 step 4) -----------------

CV_LANGUAGE_COOKIE = "jf_cv_language"  # the CV page's EN | HU, like the Feed's view
SUMMARY_LENGTH = 40  # a closed one-record section's line, as Android's
# Every key spelled out, so the strings tests see each one in use.
COUNTS = {
    "experience": "cv.count.experience",
    "education": "cv.count.education",
    "skills": "cv.count.skills",
    "languages": "cv.count.languages",
    "projects": "cv.count.projects",
    "qualifications": "cv.count.qualifications",
    "portfolio": "cv.count.portfolio",
}


def shown_cv(cvs: list[CvOut], wanted: str | None) -> CvOut | None:
    """The CV in the wanted language, else the first one; None with no CV."""
    return next((c for c in cvs if c.language == wanted), cvs[0] if cvs else None)


def first_text(values: Iterable[object], limit: int = SUMMARY_LENGTH) -> str:
    """A one-record section's line: its first filled text (a list gives its first
    entry), cut to `limit` with "…"."""
    text = ""
    for value in values:
        if isinstance(value, str):
            text = value.strip()
        elif isinstance(value, list) and value:
            text = str(value[0]).strip()
        if text:
            break
    return text if len(text) <= limit else text[: limit - 1] + "…"


def section_line(section: SectionView) -> str:
    """A closed section's line: "3 jobs", or a one-record section's own text."""
    if not section.removable and len(section.items) == 1:
        return first_text(f.value for f in section.items[0].fields)
    return tn(COUNTS[section.name], len(section.items))


def section_flagged(section: SectionView) -> bool:
    """Whether something in the section needs a look (an unsure or odd field)."""
    return section.flag is not None or any(
        f.flag for item in section.items for f in item.fields
    )


def edit_target(
    sections: list[SectionView], item: str | None, section: str | None
) -> tuple[SectionView, ItemView, bool] | None:
    """What the edit page shows: the section, the item to fill in and whether it is a
    new one. `item` is a list item's path (experience[0]) or a one-record section's
    name (contact, goal); `section` alone is Add (the section's blank). Anything else,
    or both, is None (404)."""
    if (item is None) == (section is None):
        return None
    for view in sections:
        if section is not None and view.name == section and view.blank is not None:
            return view, view.blank, True
        if item is None:
            continue
        if not view.removable and view.name == item:
            return view, view.items[0], False
        found = next((i for i in view.items if view.removable and i.path == item), None)
        if found is not None:
            return view, found, False
    return None


def item_lines(section: str, item: BaseModel) -> tuple[str, str]:
    """An item's title and subtitle, as the app shows it closed."""
    data = item.model_dump()

    def joined(*names: str, sep: str) -> str:
        return sep.join(str(data[n]) for n in names if data.get(n))

    dates = ""
    if data.get("start") or data.get("end") or data.get("current"):
        end = t("cv.now") if data.get("current") else data.get("end") or ""
        dates = f"{data.get('start') or ''} – {end}".strip(" –")
    if section == "experience":
        return joined("title", "employer", sep=" – "), dates
    if section == "education":
        return joined("degree", "school", sep=" – "), dates
    if section == "skills":
        data["level"] = level_text(data.get("level"))
        return joined("name", "level", sep=" · "), ""
    if section == "languages":
        return joined("language", "level", sep=" · "), ""
    if section == "projects":
        return joined("name", sep=""), dates
    if section == "portfolio":
        return joined("name", sep=""), display_url(data["url"])
    return joined("name", "year", sep=" · "), ""  # qualifications


def level_text(level: str | None) -> str:
    """A skill's level in the app's language ("advanced" → "Haladó"); "" for none."""
    return t(SKILL_LEVELS[level]) if level in SKILL_LEVELS else level or ""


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
                path,
                t(f"cv.field.{name}"),
                kind,
                value,
                choices,
                flags.get(path),
                tuple(level_text(c) for c in choices),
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
    reason = reason.removeprefix("Value error, ")
    if reason in BAD_VALUES:
        reason = t(BAD_VALUES[reason])
    return t("cv.error.bad_value", field=field, reason=reason)


# ---- The app's Master CV screen: the same sections, as JSON -----------------------


class CvFieldOut(BaseModel):
    path: str
    label: str
    kind: Literal["text", "lines", "check", "choice"]
    value: bool | str | list[str] | None
    choices: list[str]
    flag: str | None
    choice_labels: list[str] = []  # `choices` as the person reads them, one for one


class CvItemOut(BaseModel):
    path: str
    fields: list[CvFieldOut]
    title: str
    subtitle: str


class CvSectionOut(BaseModel):
    name: str
    title: str
    items: list[CvItemOut]
    removable: bool
    flag: str | None
    blank: CvItemOut | None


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
