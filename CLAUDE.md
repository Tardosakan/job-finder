# CLAUDE.md

Guidance for Claude Code in this repository. Loaded every session, so keep it short:
history, deploy records and rollback targets go in `docs/history.md` (newest first), the
module map in `docs/architecture.md`, details in the plans (`docs/plan-*.md`).

## The project

A personal job finder: a daily collector (profession.hu, job-alert emails, ATS boards) reads
each new ad (ad page or feed + Claude Haiku facts) and ranks jobs by per-profile preferences;
a phone PWA over Tailscale shows them as swipe cards. It runs on the Asus home server
(`docs/plan-deploy-asus.md`).

## Where we are (2026-10-27, after Android step 9)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps, done in order). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android` (WSL:
  `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–9 done** (`docs/plan-android-step-1.md` … `-step-9.md`; their Logs have the
  findings): the Feed from the Asus (`GET /api/feed`) as swipe cards or a list (a Cards |
  List switch on one page), with loading, errors and pull to refresh; drag a card or use
  its buttons to decide, with Undo (`POST /api/decisions`); a tap opens the detail
  (`GET /api/jobs/{id}`, Navigation 3); a bottom tab bar (Feed, Saved); Saved opens ads in
  the browser and marks them applied. Hilt (KSP) builds everything. I wrote `greeting()`,
  `signOf()`, `signed()`, `baseUrl()`.
- **Next: step 10**, Filters (read-only), Me (theme, DataStore) and the run status
  (`GET /api/filters`, `GET /api/status`). Write its task plan first. It should also bring
  the web's layout: top bars, stage chips, colours, fonts, the web card's richer front
  (facts, tasks, requirements, posted date: needs more fields in `/api/feed`), and remember
  Cards | List. Steps 6–8's small leftovers are in their Logs.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## Setup and commands

All tooling runs through `uv` (dev tools live in the `dev` dependency group and install by default on `uv sync`).

```bash
uv sync                          # create/update .venv from uv.lock
uv run job-finder --help         # the CLI
uv add <pkg>                     # add a runtime dependency (updates pyproject.toml + uv.lock)
uv add --dev <pkg>               # add a dev dependency
uv run pytest tests/test_x.py::test_name   # run a single test
```

## The five checks

Before every commit, all of these must be clean:

```bash
uv run pytest
uv run ruff check .              # add --fix to autofix
uv run ruff format --check .     # `uv run ruff format .` to fix
uv run pyright
sh -c 'for f in src/job_finder/web/static/*.js; do node --check "$f" || exit 1; done'
```

`node --check` takes one file per call (extra arguments go to the script), hence the loop that
stops at the first error.

## How I like to work

- When a task or plan is finished, committed and pushed, remind me to run `/clear`, and first
  offer to write a short 'where we are' note. The note replaces "Where we are" above; the
  old one moves to the top of `docs/history.md`.
- After each finished phase, run /graphify . --update so the graph stays current.
- Plans mark some functions as mine ("your function"): prepare the signature, docstring and
  tests, and I write the body. Written by me so far: `place_verdict()`, `_block_fields()`,
  `mismatches()`, `_role_family()`, `ad_age()`, `parse_card_salary()`; in Kotlin `greeting()`,
  `signOf()`, `signed()`, `baseUrl()`.
- Link the plan docs instead of repeating them.
- Answer in plain, simple words, short. Result first.
- When I need to do something: one step at a time, say which window
  (Claude Code / WSL / VS Code / Asus / PowerShell), and explain each command.
- Compare new Python things to C#, except in the code I write myself ("your function"):
  there, explain it for a beginner (each building block, a small example), no C#.
- No Insight boxes unless I ask.

## Rules

- Source lives under `src/job_finder/`; with the src layout, run things through `uv run`
  rather than executing files directly.
- Commit `uv.lock` together with any dependency change.
- Keep `.env` (secrets), `*.db` and `logs/` out of the repo (`.gitignore` covers them).
- Never write the real tailnet name into the repo: docs use `<tailnet>`.
- Real ads never go into the repo. Changing the extraction prompt: bump `PROMPT_VERSION`
  (`extract/ai.py`), re-read with `job-finder enrich --limit 200`, then run
  `uv run python local/fact_checks.py` (a git-ignored check set of known tricky ads in my own
  DB). Add a check for every prompt fix.
- Schema changes are new numbered migrations in `db/migrations/`. Only the CLI migrates;
  `web` and `backup` don't, and `web` refuses an old schema and a non-loopback `--host`.
- The web app: every request needs `Tailscale-User-Login` = `ALLOWED_TAILSCALE_LOGIN`; POSTs
  must be JSON and not cross-site (CSRF); GETs open the DB `query_only`. It never imports
  `enrich`, `pipeline` or `extract.ai`, and nothing but the registry imports adapter modules
  (tests enforce both). Bump `sw.js`'s `CACHE` when `offline.html` changes; CSS/JS links go
  through `static_url()`.
- Fetching stays polite: honest `USER_AGENT`, `PoliteFetcher` (≥ 5 s spacing).
  profession.hu's ÁSZF VI.1 forbids scraping: a forbidden adapter runs only with
  `enabled = true`; profession's stays on by my choice until the email-alert adapter works.
- The app stays field-neutral: boards to follow are profile config; the IT bias still in the
  prompt and the example profile is `docs/roadmap.md` §8 ("Not tech-specific").
