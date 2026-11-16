"""What the AI calls in `ai_calls` cost, in estimated dollars, and by what for."""

from typing import Literal

from job_finder.config import price_of

Group = Literal["ads", "CVs", "other"]

# One row of `job-finder usage --csv`; the same fields as `usage_rows()` plus the cost.
CSV_HEADER = (
    "day",
    "purpose",
    "model",
    "calls",
    "failed",
    "input_tokens",
    "output_tokens",
    "usd",
)

_AD_PURPOSES = frozenset({"extract", "job_read"})


def usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """The estimated cost; an unknown model counts at the highest price."""
    input_price, output_price = price_of(model)
    return (input_tokens * input_price + output_tokens * output_price) / 1e6


def group_of(purpose: str) -> Group:
    """ads: reading job ads; CVs: every cv_* request; other: the rest."""
    if purpose in _AD_PURPOSES:
        return "ads"
    if purpose.startswith("cv_"):
        return "CVs"
    return "other"
