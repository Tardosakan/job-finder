"""Links on a CV: where one goes when clicked, and how it reads on paper.

Stdlib only, so the web app may import it (it never imports cv.render).
"""


def href(url: str) -> str:
    """Where a link goes when clicked: as written, with https:// in front when the
    person typed the bare address (github.com/szabo)."""
    return url if "://" in url else f"https://{url}"


def display_url(url: str) -> str:
    """A link as a person reads it on paper: without "https://" or "http://" at the
    front, without "www.", without a "/" at the end.

    "https://www.example.hu/galeria/" → "example.hu/galeria";
    "behance.net/szabo" stays as it is; "HTTPS://" goes as "https://" does.
    """
    for front in ("https://", "http://", "www."):
        if url[: len(front)].casefold() == front:
            url = url[len(front) :]
    return url.removesuffix("/")
