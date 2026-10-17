# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Phases 1–4 of `docs/design.md` (plan: `docs/plan-phase-1-4.md`): a daily collector for
profession.hu saved searches. Later phases (AI extraction, preferences/ranking, web swipe
feed, CV tailoring) come with their own plans and new numbered migrations.

## Architecture

- `sources/` — `JobCard`/`SearchOutcome` records and the `Source` protocol (`base.py`);
  `profession.py` parses search pages and pages through results via `PoliteFetcher`.
- `http.py` — honest `USER_AGENT`, `PoliteFetcher` (≥ 5 s spacing, one retry on 5xx/network).
- `db/` — `open_db()` = connect (WAL, foreign keys) + `migrate()` (numbered SQL files in
  `db/migrations/`, tracked with `PRAGMA user_version`); `searches.py`, `postings.py`
  (upsert by `(source, source_id)`), `runs.py`.
- `pipeline.run_collect()` runs every enabled saved search, stores cards, logs the run;
  `health.evaluate()` turns the numbers into problems; `notify.py` sends the optional
  Discord alert.
- `cli.py` — `job-finder init | search add/list/remove | collect | runs | jobs`.
- `deploy/systemd/` — user timer running `collect` daily at 07:00.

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
```

## Conventions

- Source lives under `src/job_finder/`. With the src layout, code is importable only from the installed package, so run things through `uv run` rather than executing files directly.
- Commit `uv.lock` together with any dependency change.
- `.gitignore` already excludes `.env`, `*.db` and `logs/`, which suggests local secrets, a local database file and log output are expected. Keep those out of the repo.
