"""The apply kit the app shows for one liked job (docs/plan-one-tap-apply.md).

The app never sends anything: it opens Gmail, the ad's site or the employer's form with
everything ready, and the person taps Send or Submit.
"""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel

from job_finder.apply import Route, apply_email, apply_route, email_draft
from job_finder.apply_values import (
    KSH_SHARE,
    CvLanguage,
    Pay,
    net_monthly,
    salary_ask,
    salary_text,
    start_date_text,
    start_day,
    start_text,
    typed_monthly,
    under_30,
)
from job_finder.cv.model import Contact
from job_finder.db.accounts import ApplyDetails
from job_finder.db.tailored import StoredTailored
from job_finder.extract.facts import Facts
from job_finder.jobs import (
    JobEntry,
    jobs_in,
    load_jobs,
    match_words,
    matches,
)
from job_finder.ksh import KshFigure, ksh_figure
from job_finder.web.strings import t
from job_finder.web.tailored import pdf_filename


class KitFieldOut(BaseModel):
    # "name", "email", "phone", "place", "linkedin", "salary", "start", "start_date",
    # "why"
    key: str
    label: str
    value: str
    note: str = ""  # where a worked-out value came from ("From 23 similar ads")
    headline: str = ""  # shown big above the value: the salary's net per month
    reference: str = ""  # a line to judge it by: the salary's KSH figure


class ApplyKitOut(BaseModel):
    decision_id: int
    route: Route
    chosen: bool  # the route was picked by hand (Let the app pick undoes it)
    url: str  # the ad's page ("" for a job added without a link)
    email: str | None  # the address the ad asks the CV to be sent to
    subject: str  # the apply email's, in the CV's language ("" without a CV)
    body: str
    tailored_id: int | None  # the approved CV; None: no approved CV yet
    pdf_name: str | None
    pdf_url: str | None  # where its PDF downloads ("/cv/tailored/<id>/pdf")
    fields: list[KitFieldOut]  # only the filled ones, in this order


# Each field's label, spelled out so the strings tests see every key in use.
FIELD_LABELS = {
    "name": "apply.field.name",
    "email": "apply.field.email",
    "phone": "apply.field.phone",
    "place": "apply.field.place",
    "linkedin": "apply.field.linkedin",
    "salary": "apply.field.salary",
    "start": "apply.field.start",
    "start_date": "apply.field.start_date",
    "why": "apply.field.why",
}


class RouteIn(BaseModel):
    route: Route | None  # None: the app picks it again


def route_of(row: sqlite3.Row, ad_text: str | None) -> Route:
    """A saved_jobs() row's route; ad_text: the ad's text, if it was read."""
    return apply_route(row["url"] or "", apply_email(ad_text), row["apply_route"])


def _linkedin(contact: Contact) -> str:
    return next((link for link in contact.links if "linkedin." in link.casefold()), "")


@dataclass(frozen=True)
class Worked:
    """The per-job answers (docs/plan-apply-values.md), already in the job's language."""

    salary: str = ""
    salary_note: str = ""
    salary_net: str = ""  # "≈ 640 000 Ft nettó/hó" (docs/plan-salary-row.md)
    salary_reference: str = ""  # "KSH 2025, rendszergazda: 937 570 Ft (…)"
    start: str = ""
    start_date: str = ""


def list_job_for(picked: Sequence[str], *texts: str) -> JobEntry | None:
    """The job of the built-in list that an ad is (its title, the AI's job title): among
    the account's picked jobs, else the whole list, the match with the longest name
    (match_words); a tie goes to the first in pick or list order."""
    for ids in (picked, tuple(load_jobs())):
        found = jobs_in(ids, *texts)
        if found:
            return max(found, key=lambda entry: match_words(entry, *texts))
    return None


def similar_pay(
    rows: Sequence[tuple[int, str | None, str, str, Pay]],
    posting_id: int,
    facts: Facts,
    job: JobEntry | None = None,
) -> list[Pay]:
    """The pay of ads like this one, never the ad itself: with a list job, the ads that
    are that job (title or job type); else the same role family when the AI gave one
    (not "other"), else the same job type."""
    family = facts.role_family if facts.role_family not in (None, "other") else None
    job_type = facts.job_type.casefold()
    return [
        pay
        for pid, row_family, row_type, title, pay in rows
        if pid != posting_id
        and (
            matches(job, title, row_type)
            if job is not None
            else row_family == family
            if family
            else row_type.casefold() == job_type
        )
    ]


def _ft(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def ksh_line(figure: KshFigure, birth: date | None, today: date) -> str:
    """The KSH reference as the net for the person's age group: "KSH átlag: ≈ 580 000
    Ft nettó" (under 30: the under-30 figure when KSH gives one; else all ages)."""
    gross = figure.monthly
    if birth is not None and under_30(birth, today) and figure.under_30 is not None:
        gross = figure.under_30
    return t(
        "apply.salary_ksh_line", amount=f"{_ft(net_monthly(gross, birth, today))} Ft"
    )


def worked_out(
    details: ApplyDetails,
    *,
    facts: Facts | None,
    similar: Sequence[Pay],
    language: CvLanguage,
    today: date,
    birth: date | None = None,
    job: JobEntry | None = None,
) -> Worked:
    """The expected salary and the earliest start for one job: the gross, where it came
    from, the net per month for the person's age (birth: from the CV, None: unknown)
    and the KSH figure for the list job (job), whatever the source."""
    salary, note = details.salary, ""
    gross = typed_monthly(details.salary)
    ksh = ksh_figure(job.feor) if job is not None else None
    if details.salary_mode == "suggest":
        own = None
        if facts is not None:
            own = Pay(
                facts.salary_min_huf,
                facts.salary_max_huf,
                facts.salary_period,
                facts.weekly_hours,
            )
        # KSH only for an ad that was read and states no pay (unread: it may state some).
        baseline = ksh.monthly if ksh is not None and facts is not None else None
        ask = salary_ask(own, similar, baseline)
        if ask is not None:
            gross = ask.monthly
            if ask.basis == "range":
                note = t("apply.salary_from_range")
            elif ask.basis == "ksh":
                note = t("apply.salary_from_ksh")
            elif ksh is not None and ask.monthly > ksh.monthly:
                note = t("apply.salary_similar_more")
            elif ksh is not None and ask.monthly < KSH_SHARE * ksh.monthly:
                note = t("apply.salary_similar_less")
            else:
                note = t("apply.salary_from_similar")
        elif gross is not None:
            note = t("apply.salary_from_own")  # no estimate: the Settings figure
    net = ""
    if gross is not None:
        salary = salary_text(gross, language)
        amount = f"{_ft(net_monthly(gross, birth, today))} Ft"
        net = t("apply.salary_net", amount=amount)
    reference = ""
    if job is not None and ksh is not None:
        reference = ksh_line(ksh, birth, today)
    day = start_day(
        details.start_mode,
        today=today,
        weeks=details.start_weeks,
        on=details.start_date,
    )
    return Worked(
        salary=salary,
        salary_note=note,
        salary_net=net,
        salary_reference=reference,
        start=start_text(
            details.start_mode,
            day,
            weeks=details.start_weeks,
            text=details.start,
            language=language,
        ),
        start_date=start_date_text(day, language) if day else "",
    )


def kit_out(
    row: sqlite3.Row,
    *,
    ad_text: str | None,
    tailored: StoredTailored | None,
    contact: Contact | None,
    details: ApplyDetails,
    worked: Worked | None = None,
) -> ApplyKitOut:
    """row: a saved_jobs() row; tailored: its CV when approved (None otherwise);
    contact: from the approved master CV in the CV's language; worked: the salary and
    start for this job (None: as typed in Settings)."""
    worked = worked or Worked(salary=details.salary, start=details.start)
    email = apply_email(ad_text)
    route = apply_route(row["url"] or "", email, row["apply_route"])
    title = row["title"] or ""
    why = tailored.cv.why if tailored else ""
    subject = body = ""
    if tailored is not None and contact is not None:
        subject, body = email_draft(
            title=title,
            language=tailored.language,
            why=why,
            name=contact.name,
            sign_off=details.sign_off,
        )
    values = {
        "name": contact.name if contact else "",
        "email": (contact.email or "") if contact else "",
        "phone": (contact.phone or "") if contact else "",
        "place": (contact.place or "") if contact else "",
        "linkedin": _linkedin(contact) if contact else "",
        "salary": worked.salary,
        "start": worked.start,
        "start_date": worked.start_date,
        "why": why,
    }
    notes = {"salary": worked.salary_note}
    headlines = {"salary": worked.salary_net}
    references = {"salary": worked.salary_reference}
    return ApplyKitOut(
        decision_id=row["decision_id"],
        route=route,
        chosen=row["apply_route"] is not None,
        url=row["url"] or "",
        email=email,
        subject=subject,
        body=body,
        tailored_id=tailored.id if tailored else None,
        pdf_name=pdf_filename(row["title"], row["company"]) if tailored else None,
        pdf_url=f"/cv/tailored/{tailored.id}/pdf" if tailored else None,
        fields=[
            KitFieldOut(
                key=key,
                label=t(FIELD_LABELS[key]),
                value=value,
                note=notes.get(key, ""),
                headline=headlines.get(key, ""),
                reference=references.get(key, ""),
            )
            for key, value in values.items()
            if value
        ],
    )
