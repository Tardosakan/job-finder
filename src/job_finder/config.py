"""Settings read from the environment (and a local .env file)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

MIN_REQUEST_INTERVAL = 5.0


@dataclass(frozen=True)
class Settings:
    db_path: Path
    log_dir: Path
    request_interval: float
    retry_wait: float
    discord_webhook_url: str | None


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
    )
