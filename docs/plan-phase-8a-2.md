# Phase 8a, step 2: email-alert source (IMAP) — Implementation Plan

Date: 2026-10-21 · Spec: `docs/roadmap.md` §4.1, §4.2 (item 1 and the ad-page decision),
§6 (rows "Adapter interface", "Run log"), §8 (8a.2). Builds on `docs/plan-phase-8a-1.md`.

**Goal:** a new adapter reads the alerts-only Gmail account over IMAP, turns each
profession.hu alert email into job cards stored under source `profession` with the ad's
own id (so they merge with scraped postings), and moves every processed email to a
"done" label. Ad pages are fetched only while the profession adapter is on; with it off,
the AI reads the email's text for that job.

**Architecture:** `sources/email_alerts.py` is the adapter (`email`, terms "own inbox").
It talks to the mailbox through a small `Mailbox` protocol (an `imaplib` wrapper in
production, a fake in tests) and hands each email to a per-sender parser found like the
adapters are: a module-level `ALERT_PARSER`. The profession.hu parser lives in
`sources/profession_alert.py`, so deleting `profession*.py` still leaves a working app.
The pipeline learns one new thing, a collector without saved searches, and `upsert_cards`
learns one: an alert card only fills gaps in a posting, never overwrites it.

**Tech:** Python 3.12 stdlib (`imaplib`, `email`), BeautifulSoup (already a dependency).
No new dependency.

## Global constraints

- One migration, `0005_alerts.sql` (schema 5). `test_db.py`'s `LATEST_VERSION == 4` pin
  becomes 5: the one existing test edited, as roadmap §8 planned. All other existing tests
  stay unedited.
- The app password is **never** in `sources.toml` or the repo: env `JOB_FINDER_IMAP_PASSWORD`
  (`.env` on the Asus, typed by hand). A missing password with `[sources.email]` on is a
  config error (exit 2), naming the variable.
- Committed fixtures hold no personal data: no real address (only `@example.com`), no
  first name in the greeting, no tracking tokens (`click_from_newsletter/<token>`,
  `s_login_id`, `nid`, `pm_event_id`, unsubscribe tokens), no `Received`/DKIM headers,
  and invented companies, titles and ids (as `tests/fixtures/profession/` does).
  `local/alerts/` stays git-ignored. A test enforces the patterns (Task 0).
- profession.hu alert cards: `source = "profession"`, `source_id` = the ad id from the
  link, `url` = `https://www.profession.hu/allas/<slug-or-id>` with no query and no
  `/click_from_newsletter/...` tail.
- Ad pages: only `enrich`'s existing path through the profession adapter fetches them, so
  they are fetched only while `[sources.profession] enabled = true` (roadmap §4.2). The
  email adapter never makes an HTTP request.
- Don't deploy. Deploy note in Task 6, not run.

## What the real alerts look like (from `local/alerts/`, 5 emails, 2026-10-12…21)

- Sender `"Profession.hu" <allasertesito@profession.hu>`, HTML only, UTF-8.
  `Authentication-Results` from `mx.google.com`: `dkim=pass header.i=@profession.hu`.
- **Two kinds:**
  - *Saved-search alert* ("15+ új állás Sales, IT support, Helpdesk"): the alert's filters
    (Sales, Angol, 1-3 év…: the alert's, not the job's), then up to 15 jobs
    (`utm_content=allasN`), then 5 "Neked ajánlott" jobs picked from browsing habits
    (`ajanlottN`, title + company only).
  - *TOP 5* ("TOP 5 állás neked válogatva"): 5 recommended jobs.
- **A job block:** `a.application-position` holds the title; the block's other lines are
  company, then place (sometimes `Hibrid • 1087 Budapest, …`), then optional lines:
  salary (`Br. 600e Ft havi bér`, `Nettó 400e - 600e Ft havi bér`, `Br. 2 200 Ft/óra bér`),
  applicants (`92 jelentkező`), applicants' average expectation (`432,5e Ft/hó nettó átlag
  bérigény`: **not** the job's salary), a Premium promo line, `Megnézem`. Each job has 2–3
  links to the same ad.
- **Ad links:** `/allas/<slug>-3021696[/click_from_newsletter/<token>/<date>]?utm…` or, for
  promoted ads, `/allas/3009952?…&s_login_id=…`. The id is the last number of the first
  path segment after `/allas/`.
- "Hibrid • <place>" is already how scraped cards store location; `card_facts()` splits it,
  so the email's place string is stored as is.

## Decisions (mine, to check)

1. **"Processed" = moved to a Gmail label**, `job-finder/done` (created if missing), with
   IMAP `UID MOVE`. The inbox holds only what is still to do, the user can see what was
   read, and moving an email back to the inbox re-reads it. No DB table of message ids:
   re-reading an email is harmless (same `(source, source_id)`). Emails are fetched with
   `BODY.PEEK[]`, so reading never marks them read.
2. **Move after storing.** The collector yields one outcome per email and moves that
   email only when the pipeline asks for the next one, which is after it committed the
   cards. A crash in between re-reads one email next run; it never loses one.
3. **One outcome per email** in `run_searches`: source `email`, keyword
   `"<subject> · <MM-DD HH:MM>"`, `pages_fetched = 1`. No new email = no outcome = quiet.
4. **Silence check:** if no alert email arrived in the inbox *or* the done label for
   `quiet_days` (default 3), the adapter yields an outcome with keyword `inbox` and error
   `"no alert email for N days - check the Gmail forward"`: a warning and a Discord alert.
   A broken forwarding filter must not look like a quiet week.
5. **Sender check:** only `From` addresses a parser claims are read, and only when the
   **topmost** `Authentication-Results` header (the one the alerts account's Gmail added)
   says `dkim=pass` for the parser's domain. Anything else stays in the inbox and is
   reported once per run as a warning. *To verify on the first forwarded email;* if Gmail
   forwarding breaks DKIM, we learn it from that warning, not from silent data.
6. **Recommended jobs are kept** (TOP 5 and "Neked ajánlott"): the ranker filters them like
   any other. *Your call:* say so if you'd rather keep only the saved-search matches
   (one line in the parser).
7. **An alert card fills gaps, never overwrites:** for an existing posting it sets
   `last_seen`, fills columns that are NULL or `'[]'`, and keeps `url`. Searched sources
   run before alert collectors in a run, so a scraped card is never skipped by the
   in-run dedup in favour of the thinner email card.
8. **The email's text for a job** (title, company, place, salary lines, plus a header
   line `profession.hu állásértesítő, <date>`; never the alert's own filter lines) is kept
   in `postings.alert_text`. `enrich` turns it into a `posting_details` row with
   `origin = 'alert'` when the posting's source has no detail source this run. If the
   profession adapter is on later, that row counts as pending, the fetched page replaces
   it (`origin = 'page'`), and the extraction made from the email text is deleted so the
   AI reads the page. No prompt change, so no `PROMPT_VERSION` bump.
9. **Run-log record (deferred from step 1):** table `run_sources(run_id, source,
   display_name, terms_status, forbidden)`, one row per adapter that ran. `job-finder runs`
   is unchanged for now.
10. **Window:** only emails received in the last `max_age_days` (default 7) are read, so a
    first run on an old inbox doesn't flood the feed; older ones stay in the inbox.

## Review focus

1. The Gmail forward or the alerts account stops delivering → after `quiet_days` the run
   is a warning naming the forward (Task 3 test `test_silence_warns_after_quiet_days`).
2. profession.hu changes the email layout → an email gives 0 jobs → that outcome has no
   cards and the run warns or fails like a broken search page, and the email is **not**
   moved, so it is re-read after the fix (Task 3 test).
3. The same job arrives by email and by scraping in one run, or on different days →
   one posting, the scraper's categories/requirements/tags/url kept
   (Task 2 `test_alert_card_fills_gaps_only`, Task 4 `test_scraped_card_wins_in_one_run`).
4. Wrong or revoked app password / IMAP down → one `inbox` outcome with the error,
   profession searches still run, and nothing is moved (Task 3 test).
5. Profession adapter off and only the email adapter on → the run is not "No saved
   searches"/"Check sources.toml" failed (Task 4 test
   `test_only_alert_collector_is_not_a_failed_run`).

---

### Task 0: Anonymised fixtures and a leak guard

**Files:** create `local/anonymise_alert.py` (git-ignored, the user's tool, not committed),
`tests/fixtures/alerts/search_alert.eml`, `tests/fixtures/alerts/top5.eml`,
`tests/fixtures/alerts/README.md`; test `tests/test_alert_fixtures.py` (new).

- The fixtures keep the real markup structure but are cut down and invented: the search
  alert has 4 matches (one promoted id-only link, one `Hibrid •`, one with salary +
  `jelentkező` + `bérigény` + promo line, one hourly wage) and 2 "ajánlott" jobs; the TOP 5
  has 3 jobs. Ids `3100001…`, companies `Példa … Kft.`, greeting `Kedves Teszt!`, `To:
  alerts@example.com`, tokens `TOKEN`, numeric ids `0`. Headers: only `From`, `To`,
  `Subject`, `Date`, `Message-ID` (`@example.com`), `MIME-Version`, `Content-Type`, and one
  invented `Authentication-Results: mx.google.com; dkim=pass header.i=@profession.hu`.
- [x] Test first: `test_fixtures_hold_no_personal_data` scans every file in
  `tests/fixtures/alerts/`: every address is `@example.com` or `@profession.hu`
  (including `ugyfelszolgalat@`), no `click_from_newsletter/` followed by anything but
  `TOKEN/`, `s_login_id=`/`nid=`/`pm_event_id=` only followed by `0`, no `/leiratkozas/`
  or `/unsubscribe?r=` token, no `Received:`/`DKIM-Signature:`/`ARC-` headers, greeting is
  `Kedves Teszt!`. Red (no fixtures), then build them, green.
- [x] Commit `test: anonymised profession.hu alert fixtures`.

### Task 1: The profession.hu alert parser

**Files:** create `sources/profession_alert.py`; modify `sources/base.py`; test
`tests/test_profession_alert.py` (new).

**Interfaces (produces):**
- `base.AlertParse(kind: str, cards: list[JobCard], parse_errors: list[str])` (frozen
  dataclass; `kind` is `"search"` or `"top"`).
- `base.AlertParser(senders: frozenset[str], dkim_domain: str, parse: Callable[[str, date], AlertParse])`
  (frozen dataclass): `parse(html, received_on)`.
- `JobCard` gains two last fields with defaults: `from_alert: bool = False`,
  `alert_text: str | None = None`.
- `profession_alert.ALERT_PARSER` (senders `{"allasertesito@profession.hu"}`, domain
  `profession.hu`), `parse_alert(html: str, received_on: date) -> AlertParse`,
  `ad_id(href: str) -> str | None`, `canonical_ad_url(href: str) -> str`.
- Cards: `source="profession"`, `from_alert=True`, `categories/requirements/employment/tags = ()`,
  `experience/posted_text/posted_on = None`, `alert_text` per Decision 8.

- [x] Tests first (against the Task 0 fixtures), red:
  - `test_search_alert_gives_matches_and_recommendations` (6 cards, ids and titles in order).
  - `test_top5_alert` (3 cards, `kind == "top"`).
  - `test_ad_id_and_url` (parametrised: slug + `click_from_newsletter` tail; promoted
    `/allas/3100002?…`; a slug with other numbers in it `l-2-szintu-…-3100003`;
    a company link `/allasok/…` → `None`).
  - `test_one_card_per_ad_despite_several_links`.
  - `test_block_fields`: place keeps `Hibrid • …`; salary is `Br. 600e Ft havi bér`;
    the `bérigény` and `jelentkező` lines and the promo line are **not** salary;
    a recommended job has `location is None and salary is None`.
  - `test_alert_text_has_no_alert_filters` (no "Angol", "Középiskola" from the header).
  - `test_broken_block_is_a_parse_error_not_a_crash` (a title link without an id).
- [x] Implement. **Your piece:** `_block_fields(lines: list[str]) -> tuple[str | None, str | None]`
  (place, salary) from a block's lines after title and company (see below).
- [x] Green; five checks clean. Commit `feat(sources): parse profession.hu alert emails`.

### Task 2: Migration 0005 and gap-filling upsert

**Files:** create `db/migrations/0005_alerts.sql`; modify `db/postings.py`,
`db/details.py`, `db/runs.py`, `tests/test_db.py` (pin 4 → 5 only); test
`tests/test_alert_storage.py` (new).

- Migration: `postings.alert_text TEXT`; `posting_details.origin TEXT NOT NULL DEFAULT 'page'
  CHECK (origin IN ('page', 'alert'))`; table `run_sources` (Decision 9, PK `(run_id, source)`,
  `ON DELETE CASCADE`).
- **Interfaces (produces):** `upsert_cards` unchanged signature; a card with `from_alert`
  updates per Decision 7, and every card sets `alert_text = COALESCE(?, alert_text)`.
  `save_detail(..., origin: str = "page")`; `pending_details` also returns rows with
  `d.origin = 'alert'`; `save_detail` with origin `page` over an `alert` row deletes that
  posting's extractions in the same transaction. `runs.record_sources(conn, run_id,
  rows: Iterable[tuple[str, str, Terms]])` (source, display name, terms).
- [x] Tests first, red: `test_alert_card_fills_gaps_only` (scraped first, then alert:
  categories, url, location kept, `last_seen` moved, `alert_text` set),
  `test_scraped_card_overwrites_alert_card` (alert first, then scraped: scraper values),
  `test_new_alert_card_is_inserted`, `test_alert_detail_is_pending_for_a_page`,
  `test_page_replaces_alert_detail_and_drops_its_extraction`, `test_record_sources`.
- [x] Implement; green; checks clean. Commit `feat(db): alert text, detail origin, run_sources (schema 5)`.

### Task 3: The IMAP adapter

**Files:** create `sources/email_alerts.py`; modify `sources/registry.py`; test
`tests/test_email_alerts.py` (new, a `FakeMailbox`).

**Interfaces (produces):**
- `email_alerts.Mailbox` (Protocol): `uids(folder: str, since: date) -> list[str]`,
  `fetch(uid: str) -> bytes` (peek), `move(uid: str, folder: str) -> None`,
  `close() -> None`. `ImapMailbox(host, user, password)` implements it on
  `imaplib.IMAP4_SSL` (`select(folder, readonly=False)`, `uid("SEARCH", "SINCE", …)`,
  `uid("FETCH", uid, "(BODY.PEEK[])")`, `CREATE` done label once, `uid("MOVE", …)`).
- `EmailAlerts(mailbox_factory: Callable[[], Mailbox], parsers: Sequence[AlertParser], *,
  folder="INBOX", done_folder="job-finder/done", max_age_days=7, quiet_days=3,
  today: Callable[[], date])`; `name = "email"`, `searched = False`,
  `collect(searches) -> Iterator[SearchOutcome]` (ignores `searches`).
- `registry.alert_parsers(package="job_finder.sources") -> list[AlertParser]` (modules'
  `ALERT_PARSER`, like `available()`).
- `ADAPTER`: name `email`, display name `email alerts`, `Terms("own inbox", forbidden=False)`,
  settings `{"host", "user", "folder", "done_folder", "max_age_days", "quiet_days"}`
  (`host` default `imap.gmail.com`; `user` required). `build` reads
  `JOB_FINDER_IMAP_PASSWORD` from the environment; missing → `SourceConfigError`.
- [x] Tests first, red:
  - `test_each_email_becomes_one_outcome_and_is_moved_after_the_next_pull`
    (after the first `next()`, nothing moved; after the second, email 1 moved).
  - `test_email_without_jobs_is_not_moved` (layout change; Review focus 2).
  - `test_unknown_sender_and_failed_dkim_stay_in_inbox_with_one_warning`
    (a spoof with a lower forged `Authentication-Results` still fails).
  - `test_login_failure_is_one_inbox_outcome` (factory raises `imaplib.IMAP4.error`).
  - `test_silence_warns_after_quiet_days` and `test_recent_done_email_keeps_it_quiet`.
  - `test_only_recent_emails_are_read` (`since` passed to `uids`).
  - `test_missing_password_is_a_config_error`, `test_email_adapter_is_registered`,
    and step 1's AST test still passes (`email_alerts.py` doesn't import `profession*`).
- [x] Implement; green; checks clean. Commit `feat(sources): IMAP email-alert adapter`.

### Task 4: Pipeline: collectors without searches, run-log record

**Files:** modify `pipeline.py`, `cli.py` (`_default_sources` also returns the specs that
ran, for `run_sources`); test `tests/test_alert_pipeline.py` (new).

- `_collect_all` runs searched sources (plan order, as today) first, then every source
  with `getattr(source, "searched", True) is False`, each once with `collect([])`.
- `planned` passed to `evaluate` and `off_sources_problem` = searches run + alert
  collectors run (the user's `off_sources_problem` is unchanged).
- `run_collect(..., terms: Mapping[str, tuple[str, Terms]] = {})`: records `run_sources`
  for every source that ran.
- [x] Tests first, red: `test_alert_collector_runs_without_saved_searches`,
  `test_scraped_card_wins_in_one_run`, `test_only_alert_collector_is_not_a_failed_run`,
  `test_alert_email_with_no_jobs_warns`, `test_run_sources_recorded`,
  `test_crash_after_store_rereads_without_duplicates` (generator raises after the first
  yield; next run: same postings, one row each).
- [x] Implement; green; checks clean. Commit `feat(pipeline): alert collectors and the per-run source record`.

### Task 5: Enrich from the email text

**Files:** modify `enrich.py`, `db/details.py` (`alert_detail_candidates(conn, *, since)`);
test `tests/test_enrich_alerts.py` (new).

- `run_enrich` gains a step before `fetch_details`: for postings with `alert_text`, no
  `posting_details` row, and a source not in `sources` (its adapter is off) →
  `save_detail(origin="alert")` with `AdDetail(text=alert_text, posted_on=None,
  valid_through=None, structured={})`. Counted in `DetailStats.from_alert` (shown in the
  summary line as `from email: N`), not in `fetched`, so the "AI off" and
  ad-failure rules don't change meaning.
- [x] Tests first, red: `test_profession_off_alert_text_goes_to_the_ai` (fake extractor gets
  the alert text; no HTTP request made), `test_profession_on_fetches_the_page_instead`,
  `test_card_hidden_alert_posting_is_not_sent_to_the_ai` (same card rules as pages).
- [x] Implement; green; checks clean. Commit `feat(enrich): AI facts from the alert text when ad pages are off`.

### Task 6: Config, docs, summary

- [x] `sources.example.toml`: `[sources.email]` with `user = "alerts@example.com"`,
  every setting commented, a note that the password goes in `.env`
  (`JOB_FINDER_IMAP_PASSWORD=`) and that `sources.toml` is the only place the account
  name is written. Test `test_example_file_parses` still passes (email is not forbidden,
  so its table makes it on: the example sets `enabled = false` explicitly).
- [x] `CLAUDE.md` (architecture: `email_alerts.py`, `profession_alert.py`, `ALERT_PARSER`,
  schema 5, "Where we are"), `docs/roadmap.md` §8 8a.2 status, this plan's checkboxes.
- [x] Deploy note in `docs/plan-deploy-asus.md` "Updating later" (not run now): on the
  alerts account turn on 2-Step Verification and create an app password; on the Asus add
  `JOB_FINDER_IMAP_PASSWORD=` to `/srv/job-finder/.env` by hand (`chmod 600`), add
  `[sources.email] user = …` to `sources.toml`, then `git pull`, `uv sync --frozen`,
  `uv run job-finder init` (only the CLI migrates: schema 4 → 5), restart the web app
  (it refuses a schema its code doesn't expect), and run one `collect --no-enrich` by
  hand outside 06:25–07:40. Check: the email appears under `job-finder/done` in Gmail, the decision 5
  DKIM check passed on a forwarded email, `runs` shows the email outcomes.
- [x] Summary to you, then commit `docs: phase 8a step 2 (email alerts)`.

## Your piece (Task 1): `_block_fields`

After the title and company lines, an alert's job block has a few loose lines, and only
some of them are facts about the job. `_block_fields(lines)` decides which line is the
place and which is the salary; everything else is dropped. This is the one spot where
knowing profession.hu's wording matters more than code: "432,5e Ft/hó nettó átlag
bérigény" contains a money amount but is what *applicants* asked for, and a wrong salary
here becomes a wrong ranking reason. The tests in Task 1 pin the cases seen so far; the
choice of rule (match known salary shapes like `Br.`/`Nettó`/`bér`, or drop known noise
like `jelentkező`/`bérigény`/`Prémium` and take what's left) is yours. An allow-list misses
new salary wordings (no salary shown); a deny-list lets new noise through (a wrong
salary shown).

## Built (2026-10-21)

Tasks 0–6 done test-first on branch `phase-8a-2`; 577 tests pass after the review fixes. `_block_fields` was
written by the user: an allow-list by icon (`marker-pin-01` → place, `bank-note-02` →
salary, first match only, rows without an icon ignored); on the 5 real emails it finds a
place for all 35 non-recommended jobs and 10 salaries, none of them applicant data. Deviations (each in the plan ledger):

- `_block_fields` takes `list[BlockLine(icon, text)]`, not `list[str]`: in the real emails
  `92 jelentkező` and `… nettó átlag bérigény` sit in the same salary cell class as the
  salary, and only the salary row has the `bank-note-02` icon.
- The fixtures also replace the alert's own filters and name (one of them is a place filter that reveals the account holder's home area), the tracking pixel and the Outlook-only
  button copies. `local/anonymise_alert.py` (git-ignored) rebuilds them.
- Mailbox-level notes (login failure, unverified emails, silence) share one `inbox`
  outcome: `run_searches` keeps one row per keyword.
- In one run, an alert card for a job the scraper already returned is skipped by the
  existing in-run dedup, so one job counts once; on later runs it fills gaps.
- The deploy steps are below; `plan-deploy-asus.md` "Updating later" points here.

Final review (fresh reviewer): ready with fixes, all four Important findings fixed
test-first. Gmail has no `job-finder/done` label before the first move, so a missing
folder now has no emails. One unreadable or unmovable email no longer blocks the rest.
A page that fails over an alert row keeps the email text and stops after
`MAX_DETAIL_ATTEMPTS`. The home-area mention left this text. Deferred minors: the
"All 1 searches failed" top line when the inbox is the only outcome (profession off);
exact icon names in `_block_fields`; an email with 0 jobs ages out after `max_age_days`;
ASCII-only folder names; the socket after a failed login; real alert topics in the
fixtures.

## Deploy on the Asus (done 2026-10-21, DKIM check passed 2026-10-23)

Outside 06:25–07:40, after the merge. **Order matters:** the `.env` line is harmless to the
old code, but a `[sources.email]` table is not (the old code stops with "no adapter named
'email'"), so that table goes in only after the pull. *(The first version of this note
said to add both before the pull; corrected before it was run.)*

1. **Alerts account** (browser): turn on 2-Step Verification, create an app password
   ("job-finder Asus"), note it without spaces. Gmail serves IMAP by default.
2. **`.env` on the Asus** (any time before step 3): add on its own line, typed by hand,
   `JOB_FINDER_IMAP_PASSWORD=<16 letters>`. Check without printing it: `load_settings()`,
   then the variable's length (16) and no space. `.env` stays `-rw-------`.
3. **One maintenance window:**
   ```
   $ cd /srv/job-finder
   $ sudo systemctl stop job-finder.timer job-finder-backup.timer job-finder-web
   $ uv run job-finder backup --dir /srv/job-finder-backups     # old code: schema 4
   $ git pull && uv sync --frozen && uv run pytest -q | tail -1
   $ uv run job-finder init                                      # schema 4 -> 5
   $ nano sources.toml                                           # add below [sources.profession]:
   [sources.email]
   user = "<alerts account>"
   $ sudo systemctl start job-finder.timer job-finder-backup.timer job-finder-web
   ```
   Check `PRAGMA user_version` = 5 and that `load_source_config()` gives
   `['email', 'profession']`.
4. **First run by hand**: `uv run job-finder collect`, then `uv run job-finder runs --limit 2`.
   Expect one `email` outcome per forwarded alert, and the alerts moved under the
   `job-finder/done` label in Gmail.
   - **Decision 5 check (sender + DKIM):** a warning "left N email(s) in the inbox: could
     not verify sender or DKIM (allasertesito@profession.hu)" means Gmail forwarding broke
     the DKIM result; stop and tell Claude (the emails stay in the inbox, nothing is lost).
     Other senders listed there are just non-alert mail.
5. No unit file changes: `job-finder.service` has no network limit, so IMAP (993) works.

Rollback: stop everything, restore the backup from step 3, `git checkout <previous commit>`,
`uv sync --frozen`. The backup is needed: `job-finder web` refuses any schema other than
its own, so the old code won't serve the migrated database.

**Done 2026-10-21.** Run #13 ended as a `warning`, as expected for a first run:
- the login works;
- 6 Google account notices (`no-reply@accounts.google.com`) in the alerts inbox were
  refused as unverified, and the author archived them;
- "no alert email for 3 days": the forwarding filter only forwards new alerts, and none
  had arrived yet.

**Decision 5 check: passed (2026-10-23).** Run #17 warned about 9 emails, all rightly
refused: 6 Google account notices and 3 profession.hu non-alerts (`info@`: an employer's
reply, `noreply@`: "the employer viewed your application", `profession@`: a single job
offer). A read-only header dump of the alerts inbox (`local/peek_inbox.py`) showed the first
forwarded `allasertesito@profession.hu` alert ("TOP 5", after the 07:06 run) with the
topmost header `mx.google.com; dkim=pass header.i=@profession.hu`: DKIM survives the Gmail
forward (SPF names the forwarder, which the check ignores). The author narrowed the
forwarding filter to `from:allasertesito@profession.hu` and archived the 9 emails.
Run #18 (2026-10-24) read the first forwarded alert (20 jobs); by run #21, 5 alerts and
45 postings with email text. The daily `inbox` warning about 7 non-alerts (info@profession.hu,
Google notices) was noise: since 2026-10-27 an email from a sender no parser claims is
skipped with only a log line; a claimed sender that fails DKIM still warns.

## Not in this step

- Other sites' alerts (cvonline.hu, jobline.hu…): each is one new `*_alert.py` with an
  `ALERT_PARSER`, once they are checked to offer alerts.
- "Found by" links from an alert to a profile (phase 9a). `run_sources` shown in `runs`.
- Step 3: the author reconsiders whether the profession.hu adapter stays on.
- **Later (author's list, 2026-10-21):**
  - `ImapMailbox.__init__`: close the SSL socket when `login()` fails (it stays open until
    the process ends; harmless for one daily run).
  - ~~Say which check failed; skip Google's notices quietly.~~ Done 2026-10-27: unknown
    senders are skipped without a warning, so the note is only about failed DKIM.
  - Before the repo ever goes public: replace the real alert names and topics left in the
    fixtures and this plan ("Sales, IT support, Helpdesk", `keyword=Sales`) with invented
    ones (`local/anonymise_alert.py` + its specs rebuild the fixtures).
