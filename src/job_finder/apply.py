"""One-tap apply: how a liked job is applied to, and the email it would send.

The app never sends an application (docs/roadmap.md §1): this only works out the route
and drafts the text; the person taps Send or Submit. docs/plan-one-tap-apply.md.
"""

import re
from collections.abc import Callable, Sequence
from typing import Literal
from urllib.parse import urlsplit

Route = Literal["email", "quick", "form"]
ROUTES: tuple[Route, ...] = ("email", "quick", "form")
# The apply queue's order: the quickest route first.
ROUTE_ORDER: dict[Route, int] = {"email": 0, "quick": 1, "form": 2}

# Sites whose own Apply button sends the CV in a tap or two (a profile on the site).
QUICK_HOSTS = ("profession.hu", "linkedin.com")

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Words near an address that make it the one to send the CV to (Hungarian, English).
_APPLY_WORDS = re.compile(
    r"önéletrajz|jelentkez|pályáz|küld|cv\b|resume|résumé|apply|application|send",
    re.IGNORECASE,
)
# Lines about something else: data protection, other questions, no-reply senders.
_OTHER_WORDS = re.compile(
    r"adatvédelm|adatkezel|gdpr|privacy|dpo|noreply|no-reply|kérdés|question",
    re.IGNORECASE,
)


def apply_email(ad_text: str | None) -> str | None:
    """The address the ad asks the CV to be sent to, or None.

    An address counts when its line, or the line just before it, has an apply word
    ("send your CV to", "önéletrajzát küldje") and no word about something else
    (privacy, questions). The first such address wins.
    """
    if not ad_text:
        return None
    lines = ad_text.splitlines()
    for i, line in enumerate(lines):
        for match in _EMAIL.finditer(line):
            near = line if i == 0 else lines[i - 1] + "\n" + line
            if _APPLY_WORDS.search(near) and not _OTHER_WORDS.search(line):
                return match.group(0).rstrip(".")
    return None


def _host(url: str) -> str:
    host = (urlsplit(url).hostname or "").casefold()
    return host.removeprefix("www.")


def apply_route(url: str, email: str | None, chosen: Route | None) -> Route:
    """How this job is applied to: "email", "quick" or "form".

    url: the ad's link ("" for a job added without one); email: apply_email() of its
    ad text; chosen: the route the person picked by hand, which always wins.

    An email address in the ad means email. A link on a quick site (profession.hu,
    LinkedIn) means quick. Anything else is a form, the route that works for every
    job: the page opens with the apply kit beside it.
    """
    if chosen is not None:
        return chosen
    if email:
        return "email"
    host = _host(url)
    if any(host == q or host.endswith("." + q) for q in QUICK_HOSTS):
        return "quick"
    return "form"


_DRAFT = {
    "hu": {
        "subject": "Jelentkezés: {title}",
        "hello": "Tisztelt Címzett!",
        "intro": (
            "Jelentkezem a következő pozícióra: {title}. Az önéletrajzomat csatolom."
        ),
        "bye": "Üdvözlettel:",
    },
    "en": {
        "subject": "Application: {title}",
        "hello": "Dear Hiring Team,",
        "intro": "I am applying for the {title} position; please find my CV attached.",
        "bye": "Kind regards,",
    },
}


def email_draft(
    *,
    title: str,
    language: Literal["hu", "en"],
    why: str,
    name: str,
    sign_off: str,
) -> tuple[str, str]:
    """The subject and body of an apply email in the ad's language.

    why: the tailored CV's "why this job" text ("" for a CV written before it
    existed); sign_off: the account's own closing line, under the name ("" for none).
    """
    words = _DRAFT[language]
    parts = [words["hello"], words["intro"].format(title=title)]
    if why.strip():
        parts.append(why.strip())
    closing = f"{words['bye']}\n{name}"
    if sign_off.strip():
        closing += f"\n{sign_off.strip()}"
    parts.append(closing)
    return words["subject"].format(title=title), "\n\n".join(parts)


def queue_order[T](
    rows: Sequence[T], *, ready: Callable[[T], bool], route: Callable[[T], Route]
) -> list[T]:
    """The apply queue: rows ready to apply first, the quickest route first (email,
    quick, form), each route in the given order; then the other rows as given."""
    waiting = [row for row in rows if ready(row)]
    rest = [row for row in rows if not ready(row)]
    return sorted(waiting, key=lambda row: ROUTE_ORDER[route(row)]) + rest
