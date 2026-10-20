"""Settings read from the environment (and a local .env file)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Here, not in extract.ai: loading settings must not import the AI client (web app).
EXTRACT_MODEL = "claude-haiku-5-5"
MIN_REQUEST_INTERVAL = 5.0


@dataclass(frozen=True)
class Settings:
    db_path: Path
    log_dir: Path
    request_interval: float
    retry_wait: float
    discord_webhook_url: str | None
    extract_model: str = EXTRACT_MODEL
    max_details: int = 150  # ad pages fetched (and ads read by AI) per run at most
    detail_days: int = 14  # ads first seen longer ago are not fetched any more
    anthropic_api_key: str | None = field(default=None, repr=False)
    # Outside the repo, so a `git clean` can never delete the backups.
    backup_dir: Path = field(default_factory=lambda: Path.home() / "job-finder-backups")
    backup_keep: int = 14  # daily backups kept
    # The phone app serves only requests carrying this Tailscale-User-Login.
    allowed_tailscale_login: str | None = None
    web_port: int = 8765
    # Which adapters run (git-ignored; see sources.example.toml). Missing: none run.
    sources_path: Path = Path("sources.toml")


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
        max_details=int(env.get("JOB_FINDER_MAX_DETAILS") or 150),
        detail_days=int(env.get("JOB_FINDER_DETAIL_DAYS") or 14),
        anthropic_api_key=env.get("ANTHROPIC_API_KEY") or None,
        backup_dir=Path(
            env.get("JOB_FINDER_BACKUP_DIR") or Path.home() / "job-finder-backups"
        ).expanduser(),
        backup_keep=int(env.get("JOB_FINDER_BACKUP_KEEP") or 14),
        allowed_tailscale_login=env.get("ALLOWED_TAILSCALE_LOGIN") or None,
        web_port=int(env.get("JOB_FINDER_WEB_PORT") or 8765),
        sources_path=Path(env.get("JOB_FINDER_SOURCES") or "sources.toml"),
    )
