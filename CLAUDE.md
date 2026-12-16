# CLAUDE.md

Guidance for Claude Code in this repository. Loaded every session, so keep it short:
history, deploy records and rollback targets go in `docs/history.md` (newest first), the
module map in `docs/architecture.md`, details in the plans (`docs/plan-*.md`).

## The project

A personal job finder: a daily collector (profession.hu and other job sites, job-alert emails, ATS boards) reads
each new ad (ad page or feed + Claude Haiku facts) and ranks jobs by per-profile preferences;
a phone PWA over Tailscale shows them as swipe cards. It runs on the Asus home server
(`docs/plan-deploy-asus.md`).

## Where we are (2026-12-16, ads in English)

- **Live:** server `0cc9fc6` on the Asus since 2026-12-16 16:04 (schema 25, no migration;
  tests 3103 on the Asus). Both repos pushed; app `1de4234` (tidier Settings) is for the
  phone as release. `.env`: AI cap $10, `JOB_FINDER_TRANSLATE=subscription`.
- **Rollback to `5378546` needs a step first:** old code refuses facts with `english`:
  `UPDATE extractions SET facts = json_remove(facts, '$.english')`, or restore
  `/srv/job-finder-backups/before-english-2026-12-16.db`.
- **Built today:** English mode shows the ads in English (title, tasks, skills,
  qualifications; display only, rules and CVs use the ad's own words). New ads: the switch
  is `subscription` (free, after the reading; a failure is a Discord warning and waits for
  the next night) or `api` (about 3 cents per 500 ads). All open ads read before are done.
  Also: no Hungarian left in English mode's own texts, Settings the same on web and app.
- **Student jobs** (Filters, earlier today): hidden by the AI's `student_job` and by my
  word list, internships too, by choice: I can't apply.
- **First night of the new sites (run 72) was fine:** 1,663 new (Dev Radar 746, cvonline.hu
  453, dreamjob.hu 340, profession.hu 123), no parse errors, done 05:12. The limit was 500
  ads a night and it was used up: Dev Radar is read last, so 0 of its 695 were read.
  Unread ads wait 14 days. **The limit is 1,000 from the 12-17 run**
  (`JOB_FINDER_MAX_DETAILS=1000` in the Asus `.env`; without that line: 500).
- **My searches changed:** out műszerész, accountant, operations manager, compliance; in
  Linux engineer, network engineer and a few more I added (not listed yet).
- **First: check the night run of 12-17** (`uv run --frozen job-finder runs --limit 3` on
  the Asus): far fewer new than 1,663? Dev Radar ads read? What did the newly picked jobs
  bring, and which bring only junk? Himalayas and Jobicy: errors, how many, any use?
  First night of the free translation: any `not_translated` warning, new ads in English?
- **Then plan:** a nightly search of profession.hu's IT category (4 of 20 wanted jobs were
  never collected: their names aren't searched). No code before the plan.
- **Small, open:** "beszerzési tanácsadó" and "software implementation specialist" for
  `jobs.toml`; "Middle" in a title doesn't count as medior. Maybe: the AI records "student
  status required" apart from internships (a prompt change).
- **Turned on 2026-12-16:** Himalayas and Jobicy (remote jobs, official APIs; Jobicy is
  mostly senior), only in the Asus `sources.toml`, no deploy; first run 12-17 01:00. They
  share the 1,000 ads. Off again: `enabled = false` (copy without them:
  `sources.toml.before-remote`). Rollback to code older than a site: also take its
  `[sources.…]` block out of `sources.toml`. dreamjob.hu and cvonline.hu are forbidden by
  their terms, on by my choice.
- **Known:** a town in the title ("… - Kecskemét", cvonline.hu) or a job in three towns
  (ALDI, Dev Radar) shows as several cards. Dev Radar cuts long ads at 4,000 characters.
- **Next sites:** No Fluff Jobs (IT, ~350; how to read past 100 is unsolved); workly.hu and
  Zyntern (juniors; terms and size not checked). Not LinkedIn/Indeed; no alert emails.
- **Mine, in the app:** Filters hidden words `lakatos`, `hegesztő`.
- **Left as it is by choice:** the degree rule (MATE without an end year counts as a degree).
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342.
- **Not yet checked on the phone:** a CV approved by itself; the tidier Settings.
- **This PC's API key is rejected (401):** paid AI commands work only on the Asus.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; the master CV says
  "Microsoft 365 (World…": Word; profession.hu salary (nettó ~600 000); a profile photo.
  Results in the master CV.
- **Graph current:** `/graphify . --update` at `0cc9fc6` plus this note;
  top bridge still `create_app()` (see "Some day"). In an update, read **all** the
  code files again (free), not only the changed ones: else their links to the rest go.
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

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

The end-to-end and performance tests are not among the five (they are slower; CI runs them
on every push): `uv run pytest tests/e2e -m e2e` and
`uv run pytest tests/performance -m performance`. Plan: `docs/plan-ci.md`.

`node --check` takes one file per call (extra arguments go to the script), hence the loop that
stops at the first error.

## How I like to work

- When a task or plan is finished, committed and pushed, remind me to run `/clear`, and first
  offer to write a short 'where we are' note. The note replaces "Where we are" above; the
  old one moves to the top of `docs/history.md`.
- After each finished phase, run /graphify . --update so the graph stays current. Its doc
  reader subagents run on Haiku (`model: "haiku"`), and `docs/history.md` stays out of the
  graph (excluded in `graphify-out/.graphify_build.json`): both keep the token cost down.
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
  (`extract/ai.py`), re-read with
  `job-finder enrich --reread --limit 200` (without `--reread`, ads read with a version in
  `STILL_GOOD` are left alone; empty that list when old facts are wrong), then run
  `uv run python local/fact_checks.py` (a git-ignored check set of known tricky ads in my own
  DB). Add a check for every prompt fix.
- Schema changes are new numbered migrations in `db/migrations/`. Only the CLI migrates;
  `web` and `backup` don't, and `web` refuses an old schema and a non-loopback `--host`.
- The web app: every request needs a `Tailscale-User-Login` that belongs to an account
  (`job-finder account login`), and it sees only that account's data; POSTs must be JSON and not cross-site (CSRF); GETs open the DB `query_only`. It never imports
  `enrich`, `pipeline`, `extract.ai`, `cv.ai`, `cv.pdf`, `cv.render` or `worker`, and nothing but the
  registry imports adapter modules (tests enforce both). CV work goes through
  `ai_requests` rows that only `job-finder worker` (its own unit) acts on. Bump `sw.js`'s `CACHE` when `offline.html` changes; CSS/JS links go
  through `static_url()`.
- Fetching stays polite: honest `USER_AGENT`, `PoliteFetcher` (≥ 5 s spacing).
  profession.hu's ÁSZF VI.1 forbids scraping: a forbidden adapter runs only with
  `enabled = true`; profession's stays on by my choice, and searches every name of every
  job the accounts picked in My searches (at most 15 jobs each, 2 pages), spread over the
  night run (timer 01:00, searches end by 05:30, `collect --night`; 2026-11-18).
- The app stays field-neutral: boards to follow are profile config; the IT bias still in the
  prompt and the example profile is `docs/roadmap.md` §8 ("Not tech-specific").
