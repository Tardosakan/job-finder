"""The apply kit the app shows for one liked job (docs/plan-one-tap-apply.md).

The app never sends anything: it opens Gmail, the ad's site or the employer's form with
everything ready, and the person taps Send or Submit.
"""

import sqlite3

from pydantic import BaseModel

from job_finder.apply import Route, apply_email, apply_route, email_draft
from job_finder.cv.model import Contact
from job_finder.db.accounts import ApplyDetails
from job_finder.db.tailored import StoredTailored
from job_finder.web.strings import t
from job_finder.web.tailored import pdf_filename


class KitFieldOut(BaseModel):
    key: str  # "name", "email", "phone", "place", "linkedin", "salary", "start", "why"
    label: str
    value: str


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
    "why": "apply.field.why",
}


class RouteIn(BaseModel):
    route: Route | None  # None: the app picks it again


def route_of(row: sqlite3.Row, ad_text: str | None) -> Route:
    """A saved_jobs() row's route; ad_text: the ad's text, if it was read."""
    return apply_route(row["url"] or "", apply_email(ad_text), row["apply_route"])


def _linkedin(contact: Contact) -> str:
    return next((link for link in contact.links if "linkedin." in link.casefold()), "")


def kit_out(
    row: sqlite3.Row,
    *,
    ad_text: str | None,
    tailored: StoredTailored | None,
    contact: Contact | None,
    details: ApplyDetails,
) -> ApplyKitOut:
    """row: a saved_jobs() row; tailored: its CV when approved (None otherwise);
    contact: from the approved master CV in the CV's language."""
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
        "salary": details.salary,
        "start": details.start,
        "why": why,
    }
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
            KitFieldOut(key=key, label=t(FIELD_LABELS[key]), value=value)
            for key, value in values.items()
            if value
        ],
    )
