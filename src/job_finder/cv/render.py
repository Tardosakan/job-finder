"""Render a tailored CV to a text-based PDF with Typst (worker only: the web app never
imports this).

The template (template.typ) is one plain file, designed once: A4, one column, standard
headings, no tables, icons or text boxes. It reads its data from cv.json, so no CV text
is ever parsed as Typst markup. It uses Typst's built-in font and no @preview packages,
because the worker has no network.
"""

import io
import json
from datetime import UTC, datetime
from importlib import resources
from typing import Any

import typst
from pypdf import PdfReader

from job_finder.cv.model import Contact
from job_finder.cv.style import SectionSet
from job_finder.cv.tailored import TailoredCV

HEADINGS: dict[str, dict[str, str]] = {
    "hu": {
        "summary": "Összefoglaló",
        "experience": "Szakmai tapasztalat",
        "projects": "Projektek",
        "skills": "Készségek",
        "education": "Tanulmányok",
        "languages": "Nyelvek",
        "qualifications": "Képesítések",
    },
    "en": {
        "summary": "Summary",
        "experience": "Experience",
        "projects": "Projects",
        "skills": "Skills",
        "education": "Education",
        "languages": "Languages",
        "qualifications": "Qualifications",
    },
}
_LEVELS = {
    "hu": {
        "basic": "alapszintű",
        "intermediate": "középszintű",
        "advanced": "haladó",
        "expert": "szakértő",
    },
    "en": {k: k for k in ("basic", "intermediate", "advanced", "expert")},
}
_PRESENT = {"hu": "jelenleg", "en": "present"}
# Fixed, so the same CV gives the same bytes.
_TIMESTAMP = datetime(2000, 1, 1, tzinfo=UTC)


def _date(value: str | None, language: str) -> str:
    """'2023-03' becomes '2023.03' (hu) or '03/2023' (en); a bare year stays."""
    if not value:
        return ""
    year, _, month = value.partition("-")
    if not month:
        return year
    return f"{year}.{month}" if language == "hu" else f"{month}/{year}"


def _span(start: str | None, end: str | None, current: bool, language: str) -> str:
    first = _date(start, language)
    last = _PRESENT[language] if current else _date(end, language)
    if first and last:
        return f"{first} – {last}"
    return first or last


def _data(
    cv: TailoredCV, contact: Contact, language: str, sections: SectionSet
) -> dict[str, Any]:
    """Everything the template shows, as plain strings and lists."""
    present = {
        "summary": bool(cv.summary.strip()),
        "experience": bool(cv.experience),
        "projects": bool(cv.projects),
        "skills": bool(cv.skills),
        "education": bool(cv.education),
        "languages": bool(cv.languages),
        "qualifications": bool(cv.qualifications),
    }
    contact_line = [
        part
        for part in (contact.email, contact.phone, contact.place, *contact.links)
        if part
    ]
    return {
        "lang": language,
        "name": contact.name,
        "contact": contact_line,
        "headings": HEADINGS[language],
        "order": [s for s in sections.sections if present.get(s)],
        "summary": cv.summary.strip(),
        "experience": [
            {
                "title": j.title,
                "employer": ", ".join(p for p in (j.employer, j.place) if p),
                "span": _span(j.start, j.end, j.current, language),
                "bullets": j.bullets,
            }
            for j in cv.experience
        ],
        "projects": [
            {
                "name": p.name,
                "tools": ", ".join(p.tools),
                "span": _span(p.start, p.end, False, language),
                "description": p.description,
            }
            for p in cv.projects
        ],
        "skills": [
            {"name": s.name, "level": _LEVELS[language].get(s.level or "", "")}
            for s in cv.skills
        ],
        "education": [
            {
                "school": e.school,
                "degree": ", ".join(p for p in (e.degree, e.field) if p),
                "span": _span(e.start, e.end, False, language),
            }
            for e in cv.education
        ],
        "languages": [
            {"language": x.language, "level": x.level or ""} for x in cv.languages
        ],
        "qualifications": [
            {
                "name": q.name,
                "detail": ", ".join(p for p in (q.issuer, q.year) if p),
            }
            for q in cv.qualifications
        ],
    }


def render_pdf(
    cv: TailoredCV, contact: Contact, *, language: str, sections: SectionSet
) -> tuple[bytes, int]:
    """The CV as PDF bytes and its page count."""
    template = resources.files("job_finder.cv").joinpath("template.typ").read_bytes()
    data = json.dumps(_data(cv, contact, language, sections), ensure_ascii=False)
    # The stubs only type a path or bytes; the dict-of-files form is in the README.
    pdf = typst.compile(
        {"main.typ": template, "cv.json": data.encode("utf-8")},  # type: ignore[arg-type]
        ignore_system_fonts=True,  # only the embedded fonts: same PDF on every machine
        format="pdf",
        timestamp=_TIMESTAMP,
    )
    return pdf, len(PdfReader(io.BytesIO(pdf)).pages)
