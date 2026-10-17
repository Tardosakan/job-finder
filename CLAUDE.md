# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Early scaffold: a `uv`-managed Python 3.12 package (`uv_build` backend, src layout) with no runtime dependencies yet. The only code is a placeholder `main()` in `src/job_finder/__init__.py`, exposed as the `job-finder` console script. The README is empty and there is no `tests/` directory yet. Update this file once real architecture exists.

## Commands

All tooling runs through `uv` (dev tools live in the `dev` dependency group and install by default on `uv sync`).

```bash
uv sync                          # create/update .venv from uv.lock
uv run job-finder                # run the CLI entry point (job_finder:main)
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
