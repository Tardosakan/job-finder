"""Settings read from the environment (and a local .env file)."""

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

from job_finder.logging_setup import LogFormat

# Here, not in extract.ai: loading settings must not import the AI client (web app).
EXTRACT_MODEL = "claude-haiku-5-5"
# The worker reads the CV once and translates it once; every later check rests on it.
CV_MODEL = "claude-opus-5-5"
# Writes one tailored CV per liked job, from the master CV and the ad.
TAILOR_MODEL = "claude-opus-5-5"
MIN_REQUEST_INTERVAL = 5.0

# USD per million tokens (input, output), for estimates and the worker's cost cap.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}


def price_of(model: str) -> tuple[float, float]:
    """The model's prices; an unknown model counts at the highest, so the cap holds."""
    return PRICES_PER_MTOK.get(model) or max(PRICES_PER_MTOK.values())


# Prompt caching, as a share of the input price: our cache marks use the 1 h TTL
# (a write is 2x input); a read is 0.05x on Opus 5.5 / Sonnet 5.5, 0.1x elsewhere.
CACHE_WRITE_FACTOR = 2.0
_CACHE_READ_FACTOR = {"claude-opus-5-5": 0.05, "claude-sonnet-5-5": 0.05}


def call_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_write_tokens: int = 0,
    cache_read_tokens: int = 0,
) -> float:
    """What a call's tokens cost at the normal (not batch) price, estimated."""
    per_in, per_out = price_of(model)
    read = _CACHE_READ_FACTOR.get(model, 0.1)
    return (
        input_tokens * per_in
        + output_tokens * per_out
        + cache_write_tokens * per_in * CACHE_WRITE_FACTOR
        + cache_read_tokens * per_in * read
    ) / 1e6


type TranslateWith = Literal["api", "subscription"]


@dataclass(frozen=True)
class Settings:
    db_path: Path
    log_dir: Path
    request_interval: float
    retry_wait: float
    discord_webhook_url: str | None
    extract_model: str = EXTRACT_MODEL
    max_details: int = 500  # ad pages fetched (and ads read by AI) per run at most
    detail_days: int = 14  # ads first seen longer ago are not fetched any more
    anthropic_api_key: str | None = field(default=None, repr=False)
    # Outside the repo, so a `git clean` can never delete the backups.
    backup_dir: Path = field(default_factory=lambda: Path.home() / "job-finder-backups")
    backup_keep: int = 14  # daily backups kept
    web_port: int = 8765
    # Which adapters run (git-ignored; see sources.example.toml). Missing: none run.
    sources_path: Path = Path("sources.toml")
    cv_model: str = CV_MODEL
    tailor_model: str = TAILOR_MODEL
    # Section sets, banned phrases and lead words for tailored CVs (git-ignored).
    cv_style_path: Path = Path("cv-style.toml")
    ai_monthly_cap_usd: float = 5.0  # the worker refuses requests above this
    ai_daily_limit_usd: float = 0.50  # per account, unless the account has its own
    worker_poll_seconds: float = 3.0
    # The morning AI cost message's own channel; unset: discord_webhook_url's channel.
    discord_cost_webhook_url: str | None = None
    log_format: LogFormat = (
        "text"  # the log file: "text", or "json" (one object a line)
    )
    # Logins whose tailored CVs go through Claude Code on the owner's claude.ai
    # subscription (never another person's: the plan is one person's).
    free_cv_logins: tuple[str, ...] = ()
    claude_bin: str = "claude"  # Claude Code, for the subscription
    claude_config_dir: Path | None = None  # its login and settings; unset: ~/.claude
    # Who writes the ads' English words: "api", while an ad is read, or "subscription",
    # Claude Code on the owner's plan after the reading (no API cost).
    translate: TranslateWith = "api"


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    if env is None:
        load_dotenv(override=False)
        env = os.environ
    interval = float(env.get("JOB_FINDER_REQUEST_INTERVAL") or MIN_REQUEST_INTERVAL)
    if interval < MIN_REQUEST_INTERVAL:
        raise ValueError(
            f"JOB_FINDER_REQUEST_INTERVAL must be at least {MIN_REQUEST_INTERVAL:g} seconds"
        )
    return Settings(
        db_path=Path(env.get("JOB_FINDER_DB") or "job-finder.db"),
        log_dir=Path(env.get("JOB_FINDER_LOG_DIR") or "logs"),
        request_interval=interval,
        retry_wait=float(env.get("JOB_FINDER_RETRY_WAIT") or 30.0),
        discord_webhook_url=env.get("DISCORD_WEBHOOK_URL") or None,
        extract_model=env.get("JOB_FINDER_EXTRACT_MODEL") or EXTRACT_MODEL,
        max_details=int(env.get("JOB_FINDER_MAX_DETAILS") or 500),
        detail_days=int(env.get("JOB_FINDER_DETAIL_DAYS") or 14),
        anthropic_api_key=env.get("ANTHROPIC_API_KEY") or None,
        backup_dir=Path(
            env.get("JOB_FINDER_BACKUP_DIR") or Path.home() / "job-finder-backups"
        ).expanduser(),
        backup_keep=int(env.get("JOB_FINDER_BACKUP_KEEP") or 14),
        web_port=int(env.get("JOB_FINDER_WEB_PORT") or 8765),
        sources_path=Path(env.get("JOB_FINDER_SOURCES") or "sources.toml"),
        cv_model=env.get("JOB_FINDER_CV_MODEL") or CV_MODEL,
        tailor_model=env.get("JOB_FINDER_TAILOR_MODEL") or TAILOR_MODEL,
        cv_style_path=Path(env.get("JOB_FINDER_CV_STYLE") or "cv-style.toml"),
        ai_monthly_cap_usd=_money(env, "JOB_FINDER_AI_MONTHLY_CAP_USD", 5.0),
        ai_daily_limit_usd=_money(env, "JOB_FINDER_AI_DAILY_LIMIT_USD", 0.50),
        discord_cost_webhook_url=env.get("DISCORD_COST_WEBHOOK_URL") or None,
        log_format=_log_format(env.get("JOB_FINDER_LOG_FORMAT") or "text"),
        free_cv_logins=_logins(env.get("JOB_FINDER_FREE_CV_LOGINS") or ""),
        claude_bin=env.get("JOB_FINDER_CLAUDE_BIN") or "claude",
        claude_config_dir=(
            Path(env["JOB_FINDER_CLAUDE_CONFIG_DIR"])
            if env.get("JOB_FINDER_CLAUDE_CONFIG_DIR")
            else None
        ),
        translate=_translate_with(env.get("JOB_FINDER_TRANSLATE") or "api"),
    )


def _logins(raw: str) -> tuple[str, ...]:
    """Comma-separated logins, compared as the web app compares them (casefolded)."""
    return tuple(x.strip().casefold() for x in raw.split(",") if x.strip())


def _money(env: Mapping[str, str], name: str, default: float) -> float:
    """A dollar amount from the environment: finite and 0 or more, else ValueError."""
    try:
        value = float(env.get(name) or default)
    except ValueError:
        value = math.nan  # not a number at all: the same message below
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a number, 0 or more (got {env.get(name)!r})")
    return value


def _translate_with(raw: str) -> TranslateWith:
    value = raw.strip().lower()
    if value == "api" or value == "subscription":
        return value
    raise ValueError("JOB_FINDER_TRANSLATE must be api or subscription")


def _log_format(raw: str) -> LogFormat:
    value = raw.strip().lower()
    if value == "text" or value == "json":
        return value
    raise ValueError("JOB_FINDER_LOG_FORMAT must be text or json")
