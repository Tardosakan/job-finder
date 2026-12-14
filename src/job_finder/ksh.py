"""KSH average monthly gross earnings by FEOR'08 code (`data/ksh_earnings.toml`): the
baseline for an expected salary when an ad states no pay (docs/plan-pay-estimate.md).

Web-safe: plain data, typed by hand from the KSH table, never fetched at run time.
"""

import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

KSH_TOML = Path(__file__).parent / "data" / "ksh_earnings.toml"


@dataclass(frozen=True)
class KshFigure:
    code: str
    name: str
    monthly: int  # average gross Ft a month, all ages
    year: int
    under_30: int | None = None  # the same for employees under 30, when published


@cache
def _figures() -> dict[str, KshFigure]:
    data = tomllib.loads(KSH_TOML.read_text(encoding="utf-8"))
    return {
        code: KshFigure(
            code, raw["name"], raw["monthly"], data["year"], raw.get("under_30")
        )
        for code, raw in data["feor"].items()
    }


def ksh_figure(code: str | None) -> KshFigure | None:
    """The figure for a FEOR'08 code; None for no code or one the file doesn't have."""
    return _figures().get(code) if code else None
