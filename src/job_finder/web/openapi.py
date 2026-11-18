"""The JSON API's OpenAPI description, written to docs/api/openapi.json.

The app itself serves no /docs or /openapi.json (create_app turns them off: nothing
outside the tailnet should learn the routes). The file is made from the same routes
and pydantic models the app answers with, so it can't drift: a test compares the
committed file with a fresh one.

    uv run python -m job_finder.web.openapi > docs/api/openapi.json
"""

import json
from importlib.metadata import version
from pathlib import Path
from typing import Any

from job_finder.config import Settings
from job_finder.web.app import LOGIN_HEADER, create_app

DESCRIPTION = """\
The JSON API the Android app (and the PWA's scripts) use. It is reachable only
inside the owner's tailnet: `tailscale serve` publishes the loopback-only server
over HTTPS and adds the caller's Tailscale login as a header.

- **Who:** every request needs a `Tailscale-User-Login` that belongs to an account
  (`job-finder account login`); other logins get 403. Each account sees only its
  own data.
- **Writes:** every POST must be `application/json` (415 otherwise) and must not be
  marked `Sec-Fetch-Site: cross-site` (403): the CSRF protection.
- **Errors:** a refusal answers `{"detail": "<a sentence in the account's
  language>"}`; 422 for a value the server refuses, 409 for a state conflict.
- **AI work** (CV import, translation, tailoring) is queued here and done by the
  separate worker; the answers say the request's state, the app polls.
"""

# A settings object for building the routes only: create_app opens no database
# until a request comes, and no request ever comes here.
_OFFLINE = Settings(
    db_path=Path("unused.db"),
    log_dir=Path("logs"),
    request_interval=5.0,
    retry_wait=1.0,
    discord_webhook_url=None,
)


def api_schema() -> dict[str, Any]:
    """The /api routes' OpenAPI document, with only the schemas they use."""
    full = create_app(_OFFLINE).openapi()
    paths = {
        path: ops for path, ops in full["paths"].items() if path.startswith("/api")
    }
    schemas = full.get("components", {}).get("schemas", {})
    used = _referenced(paths, schemas)
    return {
        "openapi": full["openapi"],
        "info": {
            "title": "job-finder JSON API",
            "version": version("job-finder"),
            "description": DESCRIPTION,
        },
        "servers": [{"url": "https://asus.<tailnet>.ts.net"}],
        "security": [{"tailscaleLogin": []}],
        "paths": paths,
        "components": {
            "schemas": {name: schemas[name] for name in sorted(used)},
            "securitySchemes": {
                "tailscaleLogin": {
                    "type": "apiKey",
                    "in": "header",
                    "name": LOGIN_HEADER,
                    "description": "Set by `tailscale serve`, never by the client.",
                }
            },
        },
    }


def _referenced(start: Any, schemas: dict[str, Any]) -> set[str]:
    """Every schema name reachable through "$ref"s from `start`."""
    found: set[str] = set()
    todo = [start]
    while todo:
        node = todo.pop()
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[1]
                if name not in found:
                    found.add(name)
                    todo.append(schemas[name])
            todo.extend(node.values())
        elif isinstance(node, list):
            todo.extend(node)
    return found


def schema_text() -> str:
    """The file's exact text: stable key order, a newline at the end."""
    return json.dumps(api_schema(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    print(schema_text(), end="")
