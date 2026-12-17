# Architecture

The module map, moved out of `CLAUDE.md` on 2026-10-23. Keep it current when a module
changes; the rules that matter every session stay in `CLAUDE.md`.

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
  `profession` with the ad id, so alerts merge with scraped postings. Application
  confirmations (9e): a module-level `APPLY_PARSER` (`registry.apply_parsers()`);
  `profession_applied.py` reads "Jelentkezés sikeresen elküldve" (from
  `noreply@profession.hu`, forwarded from the person's own inbox) as (title, company);
  the adapter puts an `Application(to, title, company, sent_at)` on the outcome's
  `applications` and moves the email once the pipeline has seen it. `applied.py`
  (`record_applications()`, called by `pipeline.run_collect()`): the profile whose
  `[profiles.<name>] email` is the `To`, its one like with that title and company, if not yet applied
  (`same_name()`, written by the author) → `mark_applied()` + `tailored.send()`.
  `profession.py` (terms: "forbidden by ÁSZF VI.1") parses search pages, pages through
  results and fetches ad pages via `PoliteFetcher`; `jobposting.py` (shared) reads an ad page's
  JSON-LD. Saved searches stay in the DB, per profile.
  `dreamjob.py` and `cvonline.py` (both `forbidden`): a site's links and cards only; paging,
  refusals and ad pages are `searched.py`'s `SearchedSite` (not an adapter). cvonline.hu asks
  for 10 s between requests: `PoliteFetcher.at_least()`, never undercut by `pace()`. A source with
  `job_names = True` is searched by the names of the jobs picked in My searches
  (`searches.job_sites()` → `planned_searches()`, profession.hu always first).
  `devradar.py` (official interface, not forbidden): all its Hungarian jobs by JSON-RPC
  (`PoliteFetcher.post()`), `searched = False`; ad texts by `job_details`, possibly cut at
  4,000 characters, so never `feed_text`.
  `himalayas.py` (searched by job name, `KeywordSite`) and `jobicy.py` (its whole list):
  official APIs for remote jobs whose answers hold the whole ad (`feed_text`, no ad page).
  `pay.py` writes pay stated as numbers in profession.hu's words.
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
  only profile names in the DB are allowed (`job-finder account add` creates one).
- `http.py` — honest `USER_AGENT`, `PoliteFetcher` (≥ 5 s spacing, one retry on 5xx/network).
- `db/` — `open_db()` = connect (WAL, foreign keys) + `migrate()` (numbered SQL files in
  `db/migrations/`, tracked with `PRAGMA user_version`); `accounts.py` (9a): an account
  is a `profiles` row plus its `login` (schema 8, unique when set, stored with
  `normalise_login()`: trimmed and case-folded); `account_for_login()` is what the web
  app asks; the CLI's global `--account NAME` (default `default`) picks whose
  preferences, searches and swipes a command uses; `searches.py`, `postings.py`
  (upsert by `(source, source_id)`, sets `first_run_id`; an alert card only fills empty
  columns), `runs.py` (`run_sources`: which adapters ran under which terms);
  `decisions.py`: swipes (`like`/`pass`) with their ranking snapshot, undo, Saved,
  `applied_at` and `applied_by` (`email` | `hand`, schema 14; empty for marks made
  before it); `decided_posting_ids()` covers a whole duplicate group.
  `requests.py` (9b, schema 9): `ai_requests` (the web app queues, the worker claims;
  the uploaded PDF in `input` until `drop_pdfs()`, under `secure_delete`, at approval,
  a failed import or a new upload), `worker_spend_usd()`, `account_spend_usd()` (the
  account's local day, from `ai_calls.profile_id`, schema 19); `cv.py`: `master_cvs`, one
  draft and one approved per account and language (`save_draft`, `edit_field`,
  `remove_item`, `approve`). `tailored.py` (9c, schema 10): `tailored_cvs`, one per liked
  job (`draft` → `rendering` → `approved` → `sent` on "Mark applied"), the PDF and the
  confirmed 🟡 paths with it; `expire()` deletes the unsent ones after 30 days or when the
  job closes or goes unseen for 7 (under `secure_delete`). Schema 10 adds the request
  kinds `cv_tailor` and `cv_render` and the account setting `cv_after_like`.
  Schema 11 (9d): `profiles.photo` (the CV photo, a ≤ 1 MB JPEG/PNG) and `photo_at`;
  `accounts.set_photo()` replaces or removes it under `secure_delete`.
  `postings.mark_duplicates()`: same-site reposts, then cross-source pairs (same company
  without legal forms, same folded title, overlapping place, both seen in 7 days; the
  posting with `feed_text` is canonical; another site's copy takes over only after the
  canonical is closed or unseen for 7 days). Schema 7: `postings.posted_on_guessed`
  (a profession.hu card date with a guessed year). Schema 6: `postings.feed_text`,
  `postings.place_unclear` (only remote jobs without a stated region),
  `run_searches.cards_outside`, an index on `postings.duplicate_of`.
- `extract/` — `facts.py`: the `Facts` model (pydantic, strict JSON schema) and
  `card_facts()` fallback; `ai.py`: `ClaudeExtractor`, `PROMPT_VERSION` (bump on prompt change).
- `cv/` (9b) — the master CV, the facts every tailored CV is checked against. `model.py`
  (web-safe, pydantic only): `MasterCV` (goal, experience, education, skills with level,
  languages, projects, qualifications), `Contact` (stored apart, so no later AI call gets
  it), `ImportAnswer`; `IMPORT_SCHEMA`/`CV_SCHEMA` carry no nullable unions (with them the
  API refuses the import schema as "grammar too large"): `""` stands for none and the
  models turn it into `None`. `paths.py`: read/set/remove a field by path
  (`experience[1].end`). `checks.py`: `cv_flags()` (`date_flags()`, empty sections),
  `translation_problems()` (a translation must keep every item, date, level and name;
  only skill names may change, and `renamed_skills()` highlights those). Worker only:
  `pdf.py` (`pdf_text()` with `pypdf`: ≤ 10 pages, no password, ≥ 300 characters of text
  or it is a scan) and `ai.py` (`CvReader.read_cv()`/`translate_cv()`, `CV_MODEL` =
  Opus 5.5, structured outputs, server-side refusal fallback, `CV_*_VERSION`).
  The tailored CV (9c), web-safe: `ad.py` (`ad_problem()`: is the ad enough;
  `cv_language()`: what the ad asks for, else its own language), `tailored.py`
  (`TailorAnswer` is what the AI picks and words; `build_tailored()` copies every fact
  from the master CV), `tailor_checks.py` (`tailor_marks()`: 🔴 new claims (tools, numbers,
  names not in the master), 🟡 changed or broader wording; `rule_problems()`; computed on
  every read, so an edit is checked at once), `style.py` (section sets per role family or
  job-list field,
  banned phrases, lead words; built-ins plus an optional `cv-style.toml`). Worker only:
  `ai.py`'s `Tailor` (`TAILOR_MODEL` = Opus 5.5, `CV_TAILOR_VERSION`) and `render.py`
  (`render_pdf()` with Typst: `template.typ`, Lato from `cv/fonts/`, an optional round
  photo; kerning and letter spacing off, so the PDF's text reads right; the line under
  the name is the liked ad's title, shortened by `headline.py`'s `short_title()`, else
  the first job's title). `photo.py`
  (9d, web-safe): `photo_problem()`, is an upload a JPEG/PNG of at most `MAX_PHOTO_BYTES`.
  `mirror.py` (Android step 15, web-safe): an edit in one approved CV reaching the other
  language. `split_edit()` splits it into copied fields (`is_copied()`: contact, names,
  dates, levels, CEFR levels; `cv_translate`'s split) written at once, and translated
  ones queued as one `cv_mirror` request (`Change`: path, value, was); `aligned()`: the
  two CVs pair item for item. `db/cv.py`'s `mirror_target()` finds the other approved CV
  (none while a draft waits or the two don't pair). Schema 12 (migration `0012`) adds the
  request kind `cv_mirror`; the worker translates with `CvReader.translate_texts()`
  (`MIRROR_PROMPT`, `CV_MIRROR_VERSION`) and skips a field changed in the target since.
- `worker.py` (9b) — `job-finder worker`: claims `ai_requests` rows (`cv_import`,
  `cv_translate`) oldest first, refuses them above the month's cap
  (`JOB_FINDER_AI_MONTHLY_CAP_USD`, default 5; `cv_*`, `filters_draft` and `job_read` calls count), then above the account's daily limit (`profiles.daily_limit_usd`, NULL:
  `JOB_FINDER_AI_DAILY_LIMIT_USD`, default 0.50; `cv.error.daily_limit`), logs every call
  in `ai_calls` with its account, stores drafts in `master_cvs`; a row left `running` by a crash is failed
  on the next start. Never migrates; refuses an old schema. 9c: `cv_tailor` (writes a
  tailored CV for a like, renders it) and `cv_render` (after an edit and Approve; a failed
  render returns the CV to `draft`), and `expire()` on start and between requests.
  9d: every render takes the account's photo at that moment (`_draw()`; one Typst can't
  read is left out with a warning).
- **Applied jobs: search and a page for the phone call** (2026-12-17,
  `docs/plan-saved-search.md`): `brief.py` (`BriefWriter`, `BRIEF_PROMPT`): with an empty
  queue the worker writes `posting_briefs` (schema 26, `db/briefs.py`), what the company
  does and what the job is, in both languages, from the ad, for jobs applied to by the
  accounts in `free_cv_logins`; on the subscription, one try an hour while it is down.
  `rank.feed.applied_job()` opens closed and old ads too; `display.applied_info()` and
  `saved_search_text()` (folded; `saved.js` and the app filter on it).
- **Jobs added by hand** (2026-11-13, `docs/plan-add-job.md`): `db/added.py` — a pasted
  ad saved as a posting with `source = 'added'` and its account in `owner_id` (schema 15),
  its text in `posting_details` and a like made on save (`add_job()`), `set_heading()`
  (the author's edit, `title_edited = 1`), `remove_added()`, `read_again()`,
  `reading_states()`, `drop_orphans()` (the worker's hourly cleanup after an Undo). Every
  collector, feed and dedup query has `owner_id IS NULL`; `_LIVE` keeps owned postings
  live. `extract/heading.py` (`ClaudeHeadingReader`, `HEADING_VERSION`): title and company
  from the paste. The worker's `job_read` reads them (unless `title_edited`), then the
  facts with the unchanged extractor (`facts_for(families)`); a failed title read falls
  back to `added_title.fallback_title()`. Web: `/saved/add` (`added.html`, `added.js`),
  `POST /api/added`, `/api/added/{id}/heading|read|remove`; `/api/saved` rows carry
  `added` and `reading`. A tap on an added or applied row opens `/saved/job/{posting_id}`
  (`saved_job.html`, `_job.html`'s `detail_body`, no decision bar); a found row opens
  its ad. The Saved page is grouped by `display.saved_groups()` (Saved, then Applied
  newest first); List's 4 s "Liked · Undo" message lives in `detail.js`.
- `web/tailored.py` (9c) — the tailored CV on the phone: its stage on Saved, the check
  screen's view (`check()`: marks against the current approved master, `can_approve`),
  `pdf_filename()`. The web app queues `cv_tailor`/`cv_render` and serves the stored PDF;
  it never imports `cv.ai` or `cv.render`.
  9d: Me → CV → Photo (`photo.js` crops the centre to a 600 × 600 JPEG in the browser;
  `POST /api/me/photo` as base64 JSON, `/api/me/photo/remove`, `GET /me/photo`).
- `apply.py` + `web/apply.py` (one-tap apply, `docs/plan-one-tap-apply.md`) — each like's
  route (`apply_route()`: a hand pick, else an apply email found in the ad text by
  `apply_email()`, else a profession.hu/LinkedIn link is "quick", else "form"), the apply
  email's draft (`email_draft()`, with the tailored CV's `why`), and the apply queue's
  order (`queue_order()`). `GET /api/decisions/{id}/apply` (the kit),
  `POST /api/decisions/{id}/route`, `/apply/{id}` (`apply.html`, `apply.js`); the apply
  details live on `profiles.apply_*` (Settings). The app never sends anything.
  `apply_values.py` (`docs/plan-apply-values.md`) works out the expected salary (this
  ad's range, or the 75th percentile of similar ads from `db/extractions.pay_facts()`)
  and the earliest start (now, notice or a date, in the job's language) per job.
- `enrich.run_enrich()` runs after collection: marks duplicates, turns `feed_text` into
  the ad (`from feed`), fetches ad pages
  (`db/details.py`; only through a source's own adapter, so only while it is on), uses
  an alert email's text as the ad text (`origin = 'alert'`) for postings whose source
  fetches no pages (a page fetched later replaces it and its facts), extracts facts
  (`db/extractions.py`, token use in `ai_calls`, cache writes and reads apart (schema
  22; the system prompt carries a 1 h cache mark, `config.call_usd()` prices them);
  from `collect` and `enrich` in one
  Message Batch at half price, `ClaudeExtractor.extract_batch()`, purpose
  `extract_batch`, waiting at most 30 min; an unusable batch answer gets one live retry;
  `enrich --live` reads one at a time) and adds its problems to the run
  (`health.evaluate_enrich()`). The English words (`Facts.english`, display only: title,
  tasks, skills, qualifications) come from `JOB_FINDER_TRANSLATE`: `api` (default), the
  reading itself writes them; `subscription`, the reading doesn't ask for them and
  `translate.translate_pending()` adds them after it through Claude Code on the owner's
  plan (`cv.ai.ask_subscription()`, 20 ads a call; a failure is a run warning, and the
  ads wait for the next run, never the paid API). It judges for every account at once:
  `pref_sets = enabled_preference_sets(conn)`; an ad is skipped only when
  `hidden_for_everyone()` (every account's `card_hidden()` hides it), and the AI's
  role-family list is `union_role_families(pref_sets)`. The feed passes that union to
  `job_view(families_read=…)` (`feed.families_read()`), so another account's family
  counts as "other" for an account that doesn't list it.
- `rank/` — `match.py`: Hungarian-aware keyword matching (`term_pattern`, `find_terms`);
  `prefs.py`: `Preference` model, TOML parsing/validation; `ranker.py`: `job_view()`,
  `rank()` (computed on read, no ranking table), `card_hidden()` (skips ad fetch);
  `feed.py`: `ranked_jobs()` shared by `ranked` and the web app (leaves out swiped ads and
  postings of a run still going); `fingerprint.py`: `prefs_fingerprint()`; `report.py`: the
  `swipes --mismatches` report (`mismatches()` was written by the user).
  Preferences are stored in `db/preferences.py`; `examples/` holds the example profile;
  personal preferences go in the git-ignored `my-preferences.toml`.
- `geo.py` (web-safe; `docs/plan-distance-sort.md`): `find_town()`, `home_town()` (the
  CV's free text: postcode, district, optional county), `km()` (haversine, whole km),
  `nearest_km()`, `job_km()`. Towns come from `data/hu_towns.csv` (KSH names + GeoNames
  coordinates, built by `scripts/build_towns.py`). The web's `feed_now()` reads home from
  the approved master CV (`home_of`, HU first) and stamps `JobView.distance_km` on every
  request (nothing stored); the card's place and `/api/feed` carry it, List rows show it
  in a coloured circle in front (`display.distance_band`, near/mid/far/remote), and List
  has a `distance` sort.
- `pipeline.run_collect()` drops cards no profile's place rule keeps before storing
  (`cards_outside`; unclear ones are stored with `place_unclear`), and warns on boards
  with no jobs for 14 days (`health.quiet_boards()`). It runs every enabled saved search through its source's collector
  (searches of a source that is off are left out; `health.off_sources_problem()` fails the
  run when nothing ran because of that), stores cards, logs the run;
  `health.evaluate()` turns the numbers into problems; `notify.py` sends the optional
  Discord alert.
- `web/` — `app.py`: `create_app()`, the phone PWA (FastAPI + Jinja2 + plain JS): the Feed is home,
  with Saved, Filters (the form as on Android: where, level, languages, hidden titles, with the check banner above; `filters.js` POSTs the whole
  form for each change and reloads) and Me in its top bar (no tab bar); every request needs a `Tailscale-User-Login` that some account has (the middleware
  looks it up on a `query_only` connection and sets `request.state.account_id`; every
  route reads and writes only that account's data; `job-finder web` refuses to start
  while no account has a login); POSTs
  must be JSON and not cross-site (CSRF); GETs open the DB `query_only`. Never imports
  `enrich`, `pipeline` or `extract.ai` (a test enforces it). `sw.js` caches only `/offline`
  ("Can't reach the Asus"): bump its `CACHE` when `offline.html` changes. `display.py`:
  `card_info()`/`detail_info()` turn a `FeedJob` into the card front and the detail view
  (`_card.html`: the card, and its detail in a `<template>` that `detail.js` shows in
  `_detail_view.html`'s dialog on a tap; `_job.html` holds the shared macros).
  `salary_view()` shows a salary in the profile's `pay_period` (schema 17, the web's
  Settings page `/settings` (`settings.html`, linked from Me: Pay, Language, CV after a
  like) and the phone's Settings, `GET`/`POST /api/settings`), marked ≈ when worked out; the hours
  rule and the conversion are `job_finder/pay.py` (`weekly_hours_of()`, `convert_pay()`,
  web-safe; `docs/plan-pay-period.md`). My searches `/searches` (`searches.html`,
  `searches.js`, linked from Me and the empty Feed; `GET`/`POST /api/searches`, `POST
  /api/searches/{job_id}/remove`, `GET /api/jobs/list`): each account picks up to 15 jobs
  from the built-in job list (`data/jobs.toml`, `jobs.py`: names in Hungarian and English
  plus close ones, `suggest()`, `match_text()`; `db/jobs.py`: `account_jobs`); the page
  suggests from the embedded list while typing, free text is never sent. The collector
  searches every name of every picked job (2 pages, a keyword shared once) and records
  which keyword found which posting (`posting_keywords`); a posting that is one of your
  jobs (its title or the AI's job title holds a name) gets +3; any other −8, or −4 when
  one of your jobs' keywords found it (`rank/form.job_preferences()`, built live). Filters has no Job types
  (`docs/superpowers/specs/2026-11-18-job-list-design.md`).
  `detail.js`
  decides, undoes and keeps the count; `swipe.js` is only the drag. CSS/JS links go through
  `static_url()`, which adds `?v=<hash>` so the phone never keeps an old script.
  `api.py`: the JSON API for the Android app under `/api/` (same login and CSRF checks;
  routes in `create_app`): `feed_out()` builds `GET /api/feed` (List's rows; Pydantic
  models `FeedOut`/`FeedRowOut`, `Sort` = `display.SORTS`). `display.list_rows()` is the
  sort-then-cap (`FEED_LIST`) that the List page and the API share.
  `cv.py` (9b): the Master CV page `/cv` (Me → Master CV; `cv.js`) and `/api/cv*`:
  upload (base64 PDF inside JSON, ≤ 5 MB, `%PDF-`; 409 while one is being read), one
  language at a time (`?language=`, the `jf_cv_language` cookie) in `<details>` sections
  that fold (`section_line()`: "3 jobs"), each item edited on its own page
  `/cv/{id}/edit?item=…|section=…` (`edit_target()`, `cv_item.html`, `cv_item.js`: only
  changed fields go to `/item`, `/add` or `/field`), the mirror's Retry, highlights (the AI's unsure paths + `cv_flags()`), remove an item,
  approve (an approved import queues the other language when there is none; tapping
  approve again retries a failed translation). It never reads a PDF or calls the AI.
  For the Android app (step 12): `GET /api/cv/view` and `GET /api/tailored/{id}/view`
  send the pages' section views as JSON (`CvViewOut`, `TailoredViewOut`), and each
  `/api/saved` row (`SavedRowOut`) carries its CV (`SavedCv`: stage, `tailored_id`,
  `pdf_name` once approved), `applied_by` and `company` (step 17: the app's "Marked
  applied" notification announces email marks).
- `cli.py` — `job-finder init | account | search add/list/remove | collect [--night] | enrich |
  runs | jobs [migrate [--apply] | unlisted] | show | usage | ranked [--all] | swipes [--mismatches] | prefs list/import/enable/disable |
  backup | web | worker`. Only the CLI migrates; `web` and `backup` don't, and `web` refuses an old
  schema and a non-loopback `--host`.
- `backup.py` — `backup_database()`: SQLite online backup (WAL-safe), checked, dated,
  rotated; default folder `~/job-finder-backups`. `restore_drill()` (`job-finder
  restore-drill`, monthly timer): restores the newest backup into a temporary copy, full
  integrity check, opens it with `open_db()`, counts rows (`docs/restore.md`).
- `logging_setup.py` — the rotated file log; `JOB_FINDER_LOG_FORMAT=json` writes one JSON
  object a line (`extra=` fields kept), stderr stays text.
- `deploy/systemd/` — hardened system units (`User=tardos`, `/srv/job-finder`): `backup` at
  00:30, `restore-drill` monthly (the 1st, 00:45), `collect --night` at 01:00 (`pacing.py` spaces the profession.hu searches to end by
  05:30, never closer than 5 s), `web` (always on, `127.0.0.1:8765`, one worker, no outbound
  network, writes only to `/srv/job-finder/data/`, which holds the DB) and `worker` (9b,
  always on, outbound only to Anthropic's published API addresses, writes only to
  `/srv/job-finder/data/`). All four alert on
  failure via `job-finder-alert@.service`. Deployment to the Asus home server:
  `docs/plan-deploy-asus.md` (read-only deploy key; everything outside the
  eCryptfs-encrypted home; Tailscale and `tailscale serve` for the phone).

## Tests and CI

`tests/` holds the unit and integration tests, labelled automatically by
`tests/kinds.py` (a `conftest.py` hook); `tests/e2e/` the end-to-end tests (the real
server and Chromium through Playwright, and the collect from an alert email);
`tests/performance/` the benchmarks, `seed.py` (10,000 made-up jobs) and the Locust file.
The plain `uv run pytest` leaves out e2e and performance (`pyproject.toml` `addopts`).
`.github/workflows/ci.yml` runs the five checks, then e2e and performance, on every push.
