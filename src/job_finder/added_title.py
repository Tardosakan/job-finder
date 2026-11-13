"""The title a hand-added job gets when the AI couldn't read one (docs/plan-add-job.md)."""


def fallback_title(text: str) -> str | None:
    """A title taken from the pasted ad itself: its first line that has any text.

    Pasted ads usually start with the job's title ("Rendszergazda", "Junior Python
    Developer"). That first non-blank line, with the spaces around it trimmed, is the
    title when it is 3 to 80 characters long. Anything else (a blank paste, a first
    line that is a whole paragraph, or a stray "-" or "1") gives None, and Saved shows
    "Added job" instead.

    Examples:
        "  Rendszergazda\\n\\nLeírás…"   -> "Rendszergazda"
        "\\n\\n   \\nHelpdesk munkatárs"  -> "Helpdesk munkatárs"
        "   \\n  "                       -> None
        "OK\\nRendszergazda"             -> None (the first line is too short)
    """
    for line in text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue  # a blank line: look at the next one
        # The first line with text decides, whether it fits or not.
        return cleaned if 3 <= len(cleaned) <= 80 else None
    return None
