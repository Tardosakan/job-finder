# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Phases 1–6 of `docs/design.md` (plans: `docs/plan-phase-1-4.md`, `docs/plan-phase-5-6.md`):
a daily collector for profession.hu saved searches that reads each new ad (ad page +
Claude Haiku facts) and ranks jobs by the user's preferences. Later phases (web swipe
feed, CV tailoring) come with their own plans and new numbered migrations.

**Where we are (2026-10-19):** deployed on the Asus. Phase 7 (`docs/plan-phase-7.md`,
phone swipe app over Tailscale): Slices 0–4 done and pushed (enrich commit-before-retry;
migration 0004, `rank/feed.py`, `ranked --all`, read-only feed behind the login check;
swipes with server-side snapshot and undo; Saved + mark applied; CSRF protection, JSON-only
POST, no cross-site; Hidden tab with rescue). The Asus is untouched until Slice 6. Next:
Slice 5 (mismatch report). The user writes `mismatches()` in `rank/report.py` themselves:
prepare the surrounding code and tests, leave that function to them. Swipe gestures are
untested on a real phone until Slice 6. `_card.html` is v1; its content waits for the
user's notes from this week.

## Architecture

- `sources/` — `JobCard`/`SearchOutcome`/`AdDetail` records and the `Source`/`DetailSource`
  protocols (`base.py`); `profession.py` parses search pages, pages through results and
  fetches ad pages via `PoliteFetcher`; `profession_ad.py` reads an ad page's JSON-LD.
- `http.py` — honest `USER_AGENT`, `PoliteFetcher` (≥ 5 s spacing, one retry on 5xx/network).
- `db/` — `open_db()` = connect (WAL, foreign keys) + `migrate()` (numbered SQL files in
  `db/migrations/`, tracked with `PRAGMA user_version`); `searches.py`, `postings.py`
  (upsert by `(source, source_id)`), `runs.py`.
- `extract/` — `facts.py`: the `Facts` model (pydantic, strict JSON schema) and
  `card_facts()` fallback; `ai.py`: `ClaudeExtractor`, `PROMPT_VERSION` (bump on prompt change).
- `enrich.run_enrich()` runs after collection: marks reposts, fetches ad pages
  (`db/details.py`), extracts facts (`db/extractions.py`, token use in `ai_calls`) and adds
  its problems to the run (`health.evaluate_enrich()`).
- `rank/` — `match.py`: Hungarian-aware keyword matching (`term_pattern`, `find_terms`);
  `prefs.py`: `Preference` model, TOML parsing/validation; `ranker.py`: `job_view()`,
  `rank()` (computed on read, no ranking table), `card_hidden()` (skips ad fetch).
  Preferences are stored in `db/preferences.py`; `examples/` holds the example profile;
  personal preferences go in the git-ignored `my-preferences.toml`.
- `pipeline.run_collect()` runs every enabled saved search, stores cards, logs the run;
  `health.evaluate()` turns the numbers into problems; `notify.py` sends the optional
  Discord alert.
- `cli.py` — `job-finder init | search add/list/remove | collect | enrich | runs | jobs |
  show | usage | ranked | prefs list/import/enable/disable | backup`.
- `backup.py` — `backup_database()`: SQLite online backup (WAL-safe), checked, dated,
  rotated; default folder `~/job-finder-backups`.
- `deploy/systemd/` — hardened system units (`User=tardos`, `/srv/job-finder`): `backup` at
  06:30, `collect` at 07:00. Deployment to the Asus home server: `docs/plan-deploy-asus.md`
  (read-only deploy key; everything outside the eCryptfs-encrypted home).

## Commands

All tooling runs through `uv` (dev tools live in the `dev` dependency group and install by default on `uv sync`).

```bash
uv sync                          # create/update .venv from uv.lock
uv run job-finder --help         # CLI: init, search, collect, runs, jobs
uv add <pkg>                     # add a runtime dependency (updates pyproject.toml + uv.lock)
uv add --dev <pkg>               # add a dev dependency

uv run pytest                    # run all tests
uv run pytest tests/test_x.py::test_name   # run a single test
uv run ruff check .              # lint (add --fix to autofix)
uv run ruff format .             # format
uv run pyright                   # type-check
sh -c 'for f in src/job_finder/web/static/*.js; do node --check "$f" || exit 1; done'   # JS syntax
```

Before every commit, all of these must be clean: `pytest`, `ruff check`, `ruff format --check`,
`pyright` and the `node --check` loop. `node --check` takes one file per call (extra arguments go
to the script), hence the loop that stops at the first error.

## Conventions

- Source lives under `src/job_finder/`. With the src layout, code is importable only from the installed package, so run things through `uv run` rather than executing files directly.
- Commit `uv.lock` together with any dependency change.
- Changing the extraction prompt: bump `PROMPT_VERSION` (`extract/ai.py`), re-read with
  `job-finder enrich --limit 200`, then run `uv run python local/fact_checks.py`: a
  git-ignored check set of known tricky ads in the user's own DB (real ads never go into
  the repo). Add a check for every prompt fix.
- `.gitignore` already excludes `.env`, `*.db` and `logs/`, which suggests local secrets, a local database file and log output are expected. Keep those out of the repo.
- When a task or plan is finished, committed and pushed, remind me to run `/clear`, and first
  offer to write a short 'where we are' note.
