"""profession.hu's application confirmations: which job the email says was applied to.

"Jelentkezés sikeresen elküldve <title> állásra" arrives in the applicant's own inbox
(forwarded to the alerts inbox by a Gmail filter). It has no link or id of the job, so
it is read as title and company; its other links are "similar jobs".
"""

from bs4 import BeautifulSoup, Tag

from job_finder.sources.base import ApplyParser

_PREFIX = "Jelentkezés sikeresen elküldve "
_SUFFIX = " állásra"


def parse_confirmation(subject: str, html: str) -> tuple[str, str] | None:
    """(title, company), None for another kind of email; ValueError when unreadable."""
    subject = " ".join(subject.split())
    if not (subject.startswith(_PREFIX) and subject.endswith(_SUFFIX)):
        return None
    title = subject[len(_PREFIX) : -len(_SUFFIX)].strip()
    soup = BeautifulSoup(html, "html.parser")
    # The title's own cell; the next row's cell is "<company> | <place>".
    for cell in soup.find_all("td"):
        if _clean(cell.get_text()) != title:
            continue
        row = cell.find_parent("tr")
        below = row.find_next_sibling("tr") if row else None
        company_cell = below.find("td") if isinstance(below, Tag) else None
        if isinstance(company_cell, Tag):
            company = _clean(company_cell.get_text(" ").split("|", 1)[0])
            if company:
                return title, company
    raise ValueError(f"no company row under {title!r}")


def _clean(text: str) -> str:
    return " ".join(text.split())


APPLY_PARSER = ApplyParser(
    senders=frozenset({"noreply@profession.hu"}),
    dkim_domain="profession.hu",
    parse=parse_confirmation,
)
