# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Phases 1–6 of `docs/design.md` (plans: `docs/plan-phase-1-4.md`, `docs/plan-phase-5-6.md`):
a daily collector for profession.hu saved searches that reads each new ad (ad page +
Claude Haiku facts) and ranks jobs by the user's preferences. Later phases (web swipe
feed, CV tailoring) come with their own plans and new numbered migrations.

**Where we are (2026-10-22):** deployed on the Asus. Phase 7 (`docs/plan-phase-7.md`,
phone swipe app over Tailscale): complete (D1–D8: DB moved to `/srv/job-finder/data/`,
schema 4; `job-finder-web.service` behind `tailscale serve`; installed as a PWA; offline
screen, alert and reboot test passed; first real morning done, swipes counted on the Asus).
Card redesign + tap-for-details (`docs/plan-phase-7-cards.md`): done, deployed with 8a.1
(phone check passed: tap opens the detail view, swiping still works). Docs use
`<tailnet>` as a placeholder: never write the real tailnet name into the repo.
Next: `docs/roadmap.md` (stages A/B/C, phases 8–12; phase 8a starts with the source-adapter
refactor). profession.hu's ÁSZF VI.1 forbids scraping; its adapter stays on by the author's
choice until the email-alert adapter works. Phase 8a step 1 (`docs/plan-phase-8a-1.md`,
source adapters + `sources.toml`): **done**, deployed on the Asus (runs #10 and #11 ok,
terms line logged). Phase 8a step 2 (`docs/plan-phase-8a-2.md`, IMAP email alerts, schema 5):
**done**, deployed on the Asus (run #13: login ok; `_block_fields()`, place and salary by
icon, was written by the user).
Phase 8b (`docs/plan-phase-8b.md`, ATS boards: Greenhouse, Lever, Workable, Teamtailor +
a per-profile place filter for every source + cross-source dedup, schema 6): **done,
deployed on the Asus 2026-10-21** (run #14: 194 new, 1317 outside the place filter, 114
read by AI, 113 from the feed; the only warning was 6 Google notices, archived by the
user; Veeva via Lever near the top). `.env` on the Asus sets `JOB_FINDER_SOURCES` to the
absolute path. `place_verdict()` was written by the author. Deferred: an
edited board ad isn't re-read by the AI; a blocked board counts as a 0-job run for the
quiet warning; `countries_in` reads US state codes ("CA") as countries; Workable's
`Terms.url` is the help-center front page (swap in the exact article). Ranking findings
from run #14 (`docs/roadmap.md`, "Ranking tuning"): profiles need a field/role rule
("Junior Payroll Specialist" reached +9 on entry level alone), and old ads (posted 2022)
need an age penalty. Still open from 8a.2: the DKIM check on the first forwarded
profession.hu alert (the author reports back; `docs/plan-phase-8a-2.md`, "Deploy on the
Asus", step 4), then 8a step 3 (reconsider the profession adapter). The app must stay
field-neutral: boards to follow are profile config, and the IT bias still in the prompt
and the example profile is listed in `docs/roadmap.md` §8 ("Not tech-specific"), to be
fixed later.

**Priority order (2026-10-22, `docs/roadmap.md` §8, top):** it overrides the phase
numbers. 1 README/portfolio write-up: **mostly done** (README rewritten for a recruiter,
the old one is `docs/usage.md`; still open: the phone screenshot for the placeholder,
taken by the author with invented or blurred ads and no tailnet name). 2 ranking tuning:
the field/role rule is **deployed on the Asus 2026-10-22** (`docs/plan-ranking-families.md`:
per-profile `role_families` + `role_family_other` preferences, Haiku picks a family or
"other" with `extract-v5:<list hash>`, +3 / −8, `swipes --clear`; schema stays 6;
`_role_family()` was written by the author; rollback target `90c10f2`; 247 jobs re-read for
$0.17). Small open items: `docs/roadmap.md` §8, "Small open items". 2b, the ad-age
penalty, is **deployed on the Asus 2026-10-22** (`docs/plan-ad-age.md`: per-profile
`older_than_days` steps, weight × steps passed; a guessed-year profession.hu card date
isn't trusted (`postings.posted_on_guessed`, schema 7, backfilled by `posted_year_guessed()`
from `sources/posted_dates.py`); swipes are re-ranked as of their swipe day; `ad_age()` was
written by the author; rollback `a882e18` + backup `job-finder-2026-10-22.db`; backfill:
profession 131 guessed / 7 exact; #292 now −4). Design pass (`docs/design/README.md`):
design system and clickable phone mockups **approved 2026-10-22** (private Claude artifacts;
source in `docs/design/`). One change at approval: **no hidden-jobs view** in the app (no
Hidden tab or filter); the Filters screen shows how many jobs each hide rule hides, and
`ranked --hidden` stays. Restyle (`docs/plan-restyle.md`, phases R0–R6, each web-only:
no migration, deploy = pull + restart `job-finder-web`): **R0** (8 components into the
design system) and **R1** (strings catalogue `web/strings/en.toml` + `tests/test_strings.py`;
parsed card salary, `parse_card_salary()` written by the author; real minus sign) **done and
pushed, R1 NOT deployed yet** (steps: `docs/plan-restyle.md`, "Deploy and rollback").
**Next: deploy R1, then R2** (new skin, self-hosted fonts/icons, nav, Me with the theme
switch). Still to come: share-to-app,
profiles, master CV, tailored CV + cover letter, application tracking.

## Architecture

- `sources/` — `JobCard`/`SearchOutcome`/`AdDetail`/`Terms` records and the
  `Collector`/`Source`/`DetailSource` protocols (`base.py`). Every source is an adapter:
  a module with a module-level `ADAPTER` (`registry.AdapterSpec`: name, display name, terms
  status, build), found by `registry.available()`; nothing else imports adapter modules (a
  test enforces it). `registry.load_source_config()` reads the git-ignored `sources.toml`
  (`JOB_FINDER_SOURCES`; example: `sources.example.toml`): no file → nothing runs; a
  forbidden adapter runs only with `enabled = true`, and the CLI prints its terms status.
  `keyword.search_each()` drives keyword-searched sources (stops after a refusal).
  `email_alerts.py` (terms: "own inbox") reads an alerts-only mailbox over IMAP
  (`JOB_FINDER_IMAP_PASSWORD` from `.env`): a collector without saved searches
  (`searched = False`, run after the searched ones), one outcome per email, sender + the
  receiving Gmail's DKIM result checked, each email moved to `job-finder/done` after its
  jobs are stored, a warning after `quiet_days` without alerts. Each site's alert
  parser is a module-level `ALERT_PARSER` (`registry.alert_parsers()`);
  `profession_alert.py` makes `JobCard(from_alert=True, alert_text=...)` under source
  `profession` with the ad id, so alerts merge with scraped postings.
  `profession.py` (terms: "forbidden by ÁSZF VI.1") parses search pages, pages through
  results and fetches ad pages via `PoliteFetcher`; `profession_ad.py` reads an ad page's
  JSON-LD. Saved searches stay in the DB, per profile.
  Job boards: `greenhouse.py`, `lever.py` (EU host on a 404, logged `eu:<board>`),
  `workable.py`, `teamtailor.py` (RSS through `defusedxml`), each its own adapter and
  terms; they share `ats.py` (not an adapter): `BoardCollector` (`searched = False`,
  `empty_ok = True`, one outcome per board, 404 → "board 'x' not found", 403/429 stops
  that ATS), `job_card()`. The feed is the ad: cards carry `feed_text`, no page is
  fetched. `places.py`: each adapter states `JobCard.place = CardPlace(countries, text,
  remote)` (profession and email cards: `HU`); `place_verdict()` (written by the author)
  and `keep()` apply a profile's `PlaceRule`. `text.py`: `html_to_text()`.
  `sources.toml` also holds `[profiles.<name>]` (`countries`, `remote_regions`,
  `follow.<ats> = [boards]`; `registry.load_config()` → `SourceConfig(sources,
  profiles)`): following a board turns its ATS on, only `enabled = false` turns it off;
  only profile names in the DB are allowed (just `default` until 9a).
- `http.py` — honest `USER_AGENT`, `PoliteFetcher` (≥ 5 s spacing, one retry on 5xx/network).
- `db/` — `open_db()` = connect (WAL, foreign keys) + `migrate()` (numbered SQL files in
  `db/migrations/`, tracked with `PRAGMA user_version`); `searches.py`, `postings.py`
  (upsert by `(source, source_id)`, sets `first_run_id`; an alert card only fills empty
  columns), `runs.py` (`run_sources`: which adapters ran under which terms);
  `decisions.py`: swipes (`like`/`pass`) with their ranking snapshot, undo, Saved,
  `applied_at`; `decided_posting_ids()` covers a whole duplicate group.
  `postings.mark_duplicates()`: same-site reposts, then cross-source pairs (same company
  without legal forms, same folded title, overlapping place, both seen in 7 days; the
  posting with `feed_text` is canonical; another site's copy takes over only after the
  canonical is closed or unseen for 7 days). Schema 7: `postings.posted_on_guessed`
  (a profession.hu card date with a guessed year). Schema 6: `postings.feed_text`,
  `postings.place_unclear` (only remote jobs without a stated region),
  `run_searches.cards_outside`, an index on `postings.duplicate_of`.
- `extract/` — `facts.py`: the `Facts` model (pydantic, strict JSON schema) and
  `card_facts()` fallback; `ai.py`: `ClaudeExtractor`, `PROMPT_VERSION` (bump on prompt change).
- `enrich.run_enrich()` runs after collection: marks duplicates, turns `feed_text` into
  the ad (`from feed`), fetches ad pages
  (`db/details.py`; only through a source's own adapter, so only while it is on), uses
  an alert email's text as the ad text (`origin = 'alert'`) for postings whose source
  fetches no pages (a page fetched later replaces it and its facts), extracts facts
  (`db/extractions.py`, token use in `ai_calls`) and adds its problems to the run
  (`health.evaluate_enrich()`).
- `rank/` — `match.py`: Hungarian-aware keyword matching (`term_pattern`, `find_terms`);
  `prefs.py`: `Preference` model, TOML parsing/validation; `ranker.py`: `job_view()`,
  `rank()` (computed on read, no ranking table), `card_hidden()` (skips ad fetch);
  `feed.py`: `ranked_jobs()` shared by `ranked` and the web app (leaves out swiped ads and
  postings of a run still going); `fingerprint.py`: `prefs_fingerprint()`; `report.py`: the
  `swipes --mismatches` report (`mismatches()` was written by the user).
  Preferences are stored in `db/preferences.py`; `examples/` holds the example profile;
  personal preferences go in the git-ignored `my-preferences.toml`.
- `pipeline.run_collect()` drops cards no profile's place rule keeps before storing
  (`cards_outside`; unclear ones are stored with `place_unclear`), and warns on boards
  with no jobs for 14 days (`health.quiet_boards()`). It runs every enabled saved search through its source's collector
  (searches of a source that is off are left out; `health.off_sources_problem()` fails the
  run when nothing ran because of that), stores cards, logs the run;
  `health.evaluate()` turns the numbers into problems; `notify.py` sends the optional
  Discord alert.
- `web/` — `app.py`: `create_app()`, the phone PWA (FastAPI + Jinja2 + plain JS): Feed, Saved,
  Hidden tabs; every request needs `Tailscale-User-Login` = `ALLOWED_TAILSCALE_LOGIN`; POSTs
  must be JSON and not cross-site (CSRF); GETs open the DB `query_only`. Never imports
  `enrich`, `pipeline` or `extract.ai` (a test enforces it). `sw.js` caches only `/offline`
  ("Can't reach the Asus"): bump its `CACHE` when `offline.html` changes. `display.py`:
  `card_info()`/`detail_info()` turn a `FeedJob` into the card front and the detail view
  (`_card.html`, shown in `_detail_view.html`'s dialog on a tap). CSS/JS links go through
  `static_url()`, which adds `?v=<hash>` so the phone never keeps an old script.
- `cli.py` — `job-finder init | search add/list/remove | collect | enrich | runs | jobs |
  show | usage | ranked [--all] | swipes [--mismatches] | prefs list/import/enable/disable |
  backup | web`. Only the CLI migrates; `web` and `backup` don't, and `web` refuses an old
  schema and a non-loopback `--host`.
- `backup.py` — `backup_database()`: SQLite online backup (WAL-safe), checked, dated,
  rotated; default folder `~/job-finder-backups`.
- `deploy/systemd/` — hardened system units (`User=tardos`, `/srv/job-finder`): `backup` at
  06:30, `collect` at 07:00, and `web` (always on, `127.0.0.1:8765`, one worker, no outbound
  network, writes only to `/srv/job-finder/data/`, which holds the DB). All three alert on
  failure via `job-finder-alert@.service`. Deployment to the Asus home server:
  `docs/plan-deploy-asus.md` (read-only deploy key; everything outside the
  eCryptfs-encrypted home; Tailscale and `tailscale serve` for the phone).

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
