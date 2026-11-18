"""docs/api/openapi.json: the JSON API's description stays the same as the routes."""

import json
from pathlib import Path

from job_finder.web.openapi import api_schema, schema_text

COMMITTED = Path(__file__).parent.parent / "docs" / "api" / "openapi.json"


def test_committed_file_matches_the_routes():
    # A route or a model changed: regenerate the file and commit it with the change.
    assert COMMITTED.read_text(encoding="utf-8") == schema_text(), (
        "docs/api/openapi.json is stale: run "
        "`uv run python -m job_finder.web.openapi > docs/api/openapi.json`"
    )


def test_only_the_api_routes():
    paths = api_schema()["paths"]
    assert paths and all(path.startswith("/api/") for path in paths)
    assert "/api/feed" in paths and "/api/decisions" in paths


def test_every_reference_resolves_and_nothing_extra():
    schema = api_schema()
    names = set(schema["components"]["schemas"])
    refs = {
        ref.rsplit("/", 1)[1]
        for ref in _refs(schema)
        if ref.startswith("#/components/schemas/")
    }
    assert refs == names  # no dangling $ref, no schema only the pages use


def test_says_how_a_caller_gets_in():
    schema = api_schema()
    scheme = schema["components"]["securitySchemes"]["tailscaleLogin"]
    assert scheme == {**scheme, "type": "apiKey", "in": "header"}
    assert scheme["name"] == "Tailscale-User-Login"
    assert schema["security"] == [{"tailscaleLogin": []}]
    # Never the real tailnet in the repo.
    assert "<tailnet>" in json.dumps(schema["servers"])


def _refs(node: object) -> list[str]:
    if isinstance(node, dict):
        found = [node["$ref"]] if isinstance(node.get("$ref"), str) else []
        return found + [r for value in node.values() for r in _refs(value)]
    if isinstance(node, list):
        return [r for item in node for r in _refs(item)]
    return []
