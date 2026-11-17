"""The languages the app speaks to a person (Part 2): each account picks one."""

from typing import Literal

Language = Literal["hu", "en"]
# Hungarian first: the order the pages with no account behind them use.
LANGUAGES: tuple[Language, ...] = ("hu", "en")
