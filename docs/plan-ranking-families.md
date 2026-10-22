# Ranking tuning: per-profile job types (role families) — Implementation Plan

Date: 2026-10-22 · Spec: `docs/roadmap.md` §8, priority 2 ("Ranking tuning", item 1: the
field/role rule). The ad-age penalty (item 2) gets its own plan.

**Goal:** each profile lists the role families it wants. The AI facts (Haiku) put every
job into one of them or `"other"`; a matching family scores a bonus, `"other"` a penalty,
each with its own reason line. "Junior Payroll Specialist" (+9 in run #14) sinks however
junior it is.

**Not tech-specific (the author's rule, 2026-10-21):** family names are data the user
writes, never code. Today they are set in `my-preferences.toml`; later the filter settings
screen (design pass) edits them, and the CV step (9d) pre-fills them.

The author's list: IT support / helpdesk, system administration / IT operations, security
analyst / SOC, GRC / compliance / IT audit, network, hardware service / field technician,
software development, data / data analysis.

## Decisions

### 1. The list is a preference, not new config

```toml
[[preference]]
label = "my job type"
group = "job_type"
action = "boost"
weight = 3
role_families = ["IT support / helpdesk", "system administration / IT operations",
  "security analyst / SOC", "GRC / compliance / IT audit", "network",
  "hardware service / field technician", "software development", "data / data analysis"]

[[preference]]
label = "other job type"
group = "job_type"
action = "push_down"
weight = 8
role_family_other = true
```

- Preferences already store their match as JSON (`preferences.match`): no migration.
- Already per profile; `prefs_fingerprint()` covers it without changes.
- The filter settings screen will edit a DB row; the web app cannot write `sources.toml`.
- Validation (`prefs.py`): at most one `role_families` entry per profile;
  `role_family_other` only with one; names unique, non-empty, never `"other"`.

### 2. The AI classifies

- `Facts.role_family: str | None`, default `None` so stored v4 facts still load.
- `facts_schema(families)` builds the strict JSON schema at run time: `role_family` is an
  **enum** of the families plus `"other"` and is required. Without families the property
  is left out (no extra tokens).
- Prompt rule: choose by what the person does day to day, not by the employer's industry or
  words like "junior"; `other` when none fits well. The list goes into the user message.
- `PROMPT_VERSION = "extract-v5"`; the extractor's version is
  `extract-v5:<hash of the family list>` (order-independent), so a list edit makes every
  open job pending again with no new table. `ClaudeExtractor` gets the families from the
  enabled preferences, which `_enrich` already loads.
- Fix along the way: `delete_failed()` in `cli.py` uses the extractor's version, not the
  bare constant; `local/fact_checks.py` takes the full version.
- Several profiles (9a): the prompt gets the union of all profiles' lists; a family outside
  a profile's own list counts as "other" for that profile.
  *Built (2026-10-22): `_role_family()` treats any family outside the profile's list as
  stale (neutral). In 9a it needs the union too, to tell another profile's family
  ("other" here) from one dropped from the list (neutral until re-read).*

### 3. Scoring: push down, don't hide

| Case | Reason line | Points |
|---|---|---|
| Family in the list | `+3 my job type: security analyst / SOC` | +3 |
| `"other"` | `-8 other job type: bérszámfejtő` (the AI's `job_type`) | −8 |
| No AI facts yet (card only) | none | 0 |
| Family not in the current list (read before an edit) | none until re-read | 0 |

Hide is not the default: Haiku will misfile some edge cases ("application support" as
`other`), and a hidden job is rarely looked at again. −8 puts the +9 payroll ad at +1;
the gap between a matching job and an "other" one is 11. After about 50 real swipes, if
`swipes --mismatches` shows no liked "other" job, switch to `action = "hide"` (one line).

### 4. Existing jobs and cost

The version bump makes every open, non-duplicate posting with an ad text pending. Run once
on the Asus: `job-finder enrich --limit 1000` (the daily run reads only 150).

Cost (from the dev copy: about 4,000 input and 400 output tokens per read; prices from
`cli.py`'s `PRICES_PER_MTOK`, $0.10 / $0.50 per MTok): about $0.0006 per ad, so 500 open
jobs ≈ $0.30, 1,000 ≈ $0.60. The list adds about 60 tokens. Every list edit costs the
same again. `job-finder usage` shows the real figure. All facts are re-read with v5, so
`local/fact_checks.py` must pass. Closed and duplicate postings are not re-read; in the
mismatch report they stay neutral.

### 5. Clearing the test swipes

Today only `undo_last()` exists (the latest swipe). New: `job-finder swipes --clear`
(`decisions.clear_decisions()`): prints the counts (likes, passes, applied), asks y/N,
refuses while any swipe is marked applied unless `--include-applied`. Cleared jobs come
back into the feed. The author's 8 swipes were feature tests: clear them on the Asus after
the 06:30 backup, before the re-read.

## Files

- `src/job_finder/extract/facts.py`: `role_family`, `facts_schema()`
- `src/job_finder/extract/ai.py`: prompt rule, `extract-v5`, families + version hash
- `src/job_finder/rank/prefs.py`: `RoleFamilies` / `RoleFamilyOther`, validation, JSON
- `src/job_finder/rank/ranker.py`: `_evaluate()` branch, `_role_family()` (the author's)
- `src/job_finder/cli.py`: families to the extractor, `delete_failed` version, `swipes --clear`
- `src/job_finder/db/decisions.py`: `clear_decisions()`
- `src/job_finder/examples/it_support_preferences.toml`: both entries + header comment
- `local/fact_checks.py` (git-ignored), `docs/roadmap.md`, `CLAUDE.md`

**Schema version: stays 6.** Families live in preference JSON, the class in facts JSON, the
version in `extractions.prompt_version`.

## Tests (first)

- `test_facts.py`: schema enum + `"other"`, required; field absent without families; v4
  JSON loads with `role_family = None`.
- `test_extract_ai.py`: version changes with the list, not with its order; families in the
  user message.
- `test_prefs.py`: parse + JSON round-trip; a second `role_families`,
  `role_family_other` alone, `"other"` and duplicate names rejected.
- `test_ranker.py`: each row of the table in §3; both entries together.
- `test_fingerprint.py`: a list edit changes the fingerprint.
- `test_enrich.py`: after a list change, read postings are pending again.
- `test_decisions.py`, `test_cli.py`: `--clear` with the applied guard and y/N; cleared
  jobs return to the feed.

## Your piece: `_role_family()` in `ranker.py`

```python
def _role_family(
    match: RoleFamilies | RoleFamilyOther, job: JobView
) -> tuple[bool | None, tuple[str, ...]]:
```

About 8 lines, each a choice from §3: no AI facts → unknown; a stale family outside the
current list → unknown or "other"; the detail for "other" (the AI's `job_type`, or the
title when it is empty).

## Deploy on the Asus

1. Pull, `uv sync`, the five checks.
2. After the 06:30 backup: `job-finder swipes --clear`.
3. `job-finder prefs import my-preferences.toml` (with both new entries).
4. `job-finder enrich --limit 1000`, then `job-finder usage` and `local/fact_checks.py`.
5. Check the feed on the phone: the payroll-type ads near the bottom with `-8 other job type`.

## Later

- **A fixed general family list before the filter settings screen.** Because the family
  list is part of the prompt version, every list edit re-reads all jobs. Before the filter
  settings screen is built, change this: the AI classifies every job once into a fixed,
  general (field-neutral) family list, and the user's ticks only affect scoring, with no
  re-read.
- Switch "other" to hide if the mismatch report never shows a liked "other" job.
- Short descriptions per family in the prompt, if bare names misfile too often.
