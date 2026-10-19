"""A short name for "the preferences as they were", stored with every swipe."""

import hashlib
import json
from collections.abc import Sequence

from job_finder.rank.prefs import Preference, match_to_json


def prefs_fingerprint(prefs: Sequence[Preference]) -> str:
    """The first 12 hex digits of SHA-256 over the enabled preferences' rules.

    Each swipe stores the ranking it was shown, plus this fingerprint. The mismatch
    report (slice 5) compares it with today's: equal means "the same rules ranked it",
    different means "you have edited the weights since", so a mismatch may already be
    fixed. That only works if the same rules always give the same text:

    - only enabled preferences count, and only what changes a score: label, match,
      action, weight, negate, on_card (not `id` or `group`);
    - order-independent: sort before hashing, the file's order changes nothing;
    - stable across processes and years: hashlib.sha256 over canonical JSON
      (`json.dumps(..., sort_keys=True)`), never Python's `hash()`, which is salted
      per process. `match_to_json()` in prefs.py already turns a Match into JSON.

    C# comparison: like building a cache key from a config object. You would not use
    `GetHashCode()` (it differs between runs on .NET Core); you would serialise with
    stable property order and run `SHA256.HashData()` over the UTF-8 bytes, then take
    `Convert.ToHexString(...)[..12].ToLowerInvariant()`.
    """
    enabled = [p for p in prefs if p.enabled]
    rows = [
        {
            "label": p.label,
            "match": match_to_json(p.match),
            "action": p.action,
            "weight": p.weight,
            "negate": p.negate,
            "on_card": p.on_card,
        }
        for p in enabled
    ]

    lines = sorted(json.dumps(row, sort_keys=True) for row in rows)
    text = json.dumps(lines)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return digest[:12]
