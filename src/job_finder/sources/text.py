"""HTML ad descriptions as plain text, shared by the sources that read them."""

from bs4 import BeautifulSoup

_BLOCK_TAGS = [
    "p", "li", "ul", "ol", "div", "h1", "h2", "h3", "h4", "h5", "h6",
    "tr", "table", "section", "blockquote",
]  # fmt: skip


def html_to_text(description: str) -> str:
    """One heading or item per line, whitespace squeezed, empty lines dropped."""
    soup = BeautifulSoup(description, "html.parser")
    # Section headings come as <p>Feladatok</p> with the items after them, not inside.
    for br in soup.find_all("br"):
        br.replace_with("\n")
    # Block elements start a new line; many ads list their items as <li>.
    for block in soup.find_all(_BLOCK_TAGS):
        block.insert_before("\n")
        block.insert_after("\n")
    lines = (" ".join(line.split()) for line in soup.get_text().splitlines())
    return "\n".join(line for line in lines if line)
