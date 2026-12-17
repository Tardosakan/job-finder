# Applied jobs: search and a page for the phone call (short design)

Status: approved and built 2026-12-17 (branch `saved-search`, both repos); not deployed yet.

## Why

A company calls about an application. In a few seconds I want to find the job by its name
or company, and see what the job is, what the company does, and what I sent.

## Today

63 applied jobs (2026-12-17); all have their ad text, AI facts and a tailored CV stored.
But Applied has no search, and a tap on a found job opens the ad's own site, which may be
gone by then. Only a job added by hand has a page in the app (`/saved/job/{id}`).

## What I get

1. **Search box** on Saved › Applied. Filters while typing; by title, English title and
   company; ignores accents and capitals; every typed word must match, in any order.
   No match: "No applied job matches". ✕ clears it.
2. **Tap → the job's page in the app**, from our stored copy, top to bottom:
   - title, company, applied date; place, work mode, salary
   - **In short**: what the company does (1-2 sentences) and what the job is (1-2 sentences)
   - main tasks; what they ask for
   - buttons: the CV I sent, Open ad
   - no score and no "why this score": not useful in a call
3. Web and Android, with the same words, in Hungarian and English.

## The "In short" text

- Written by the AI from the ad only. It never guesses: if the ad doesn't say what the
  company does, the page says "The ad doesn't say what the company does."
- A recruitment agency is named as one ("recruitment agency, hiring for a client").
- Written in Hungarian and English in the same call.
- Free: on the claude.ai subscription, like the translation. If that fails, the page works
  without the text, and the night run tries again.

## Approaches

| When is the text written? | For | Against |
|---|---|---|
| **A. When I mark a job applied (picked)** | only the jobs that matter; free; ready before a call | a migration |
| B. For every ad, in the night reading | no new step | up to 1,000 ads a night for a few applied; new prompt version |
| C. When I open the page | least work for the AI | I'd wait for it while on the phone |

Approved by me 2026-12-17: A.

Search runs on the phone/in the page, not on the server: the whole list is already there,
so it is instant.

## How (builder's calls)

- Migration 0026: table `posting_briefs` (posting id, company hu/en, job hu/en, created
  at; company may be empty) and the request kind `job_brief`.
- Marking applied queues `job_brief`; the worker writes it. The web app never calls the AI.
- Once, after the deploy: write the text for the jobs already applied.
- `/saved/job/{posting_id}` also opens found jobs the account has applied to; another
  account's stay 404. The API gives Android the same data.
- The page must open for ads that are closed or old.

## Not in this

- Looking the company up on the web (later, if too many ads say nothing about it).
- Notes from the call, interview dates, the caller's phone number.
- Search on To apply: a tap there still opens the ad.

## Done when

- "muszaki" finds "műszaki"; a company name finds all its jobs.
- All 63 applied jobs open, and each has its text or says the ad doesn't tell.
- I read 10 of the texts against their ads: nothing invented.
- The five checks pass, and it is checked on the phone.

---

# Build plan

> **For agentic workers:** use superpowers:executing-plans, inline, task by task.

**Goal:** search on Saved › Applied, and a page per applied job for a phone call.

**Architecture:** the worker fills `posting_briefs` for applied jobs on the claude.ai
subscription; the web app only reads it. `/saved/job/{id}` and `/api/jobs/{id}` also answer
for applied found jobs. Search runs in the page / on the phone over a folded text the
server sends with each row.

**Simpler than "How" above:** no request kind and no queue row. The worker, when idle,
takes the newest applied job without a text. So the jobs already applied, the ones marked
by a confirmation email, and retries all work with no extra step.

**Global constraints:** the web app never imports the AI modules; only the plan owner's
accounts (`free_cv_logins`) get texts; nothing costs API money; another account's job is 404;
every text in Hungarian and English; CSS/JS through `static_url()`.

**Review focus**
1. The subscription is down: one try an hour, the page still opens without the text.
2. An answer in the wrong form: that job is skipped after two tries, the next still done.
3. Ad closed, long unseen, or now hidden by my rules: an applied job still opens.
4. Search: accents, capitals, two words in any order, only spaces, no match.
5. Two accounts: one can't open the other's applied job.

### Task 1: the texts (server)
Files: `db/migrations/0026_posting_briefs.sql`, `db/briefs.py`, `brief.py`, `worker.py`,
`cli.py`; tests `tests/test_brief.py`, `tests/test_db.py` (version 26).
- `Brief(company_hu, company_en, job_hu, job_en)`; company None when the ad doesn't say.
- `db.briefs`: `save_brief(conn, posting_id, brief, *, at)`, `brief_of(conn, posting_id)`,
  `without_brief(conn, logins, *, skip) -> Row | None` (newest applied first).
- `brief.BriefWriter(ask).write_next(conn, logins, *, now) -> bool`.

### Task 2: the page and the search (web)
Files: `rank/feed.py` (`applied_job()`), `web/app.py`, `web/display.py`
(`saved_search_text()`), `web/api.py`, templates, `static/saved.js`, `app.css`, strings;
tests `tests/test_saved_search.py`.

### Task 3: Android
Search field on Applied, the row opens the detail, the detail shows the text and no score.

### Task 4: checks, real texts read against their ads, docs, deploy

## Log

- 2026-12-17: tasks 1-3 built. The texts were read against 15 of my applied ads: the first
  prompt guessed one company from the job's tasks (CIVIL) and wrote "az ad szerint"; after the
  fix nothing invented, and 2 of the 15 (Pont Systems, CIVIL) say nothing about the company.
- **Deploy:** migration 26, so as in `docs/plan-deploy-asus.md` ("An update with a new
  migration"); restart web and worker. The worker then writes the texts of the jobs
  already applied by itself, one after the other.
- **Rollback** to schema 25 code: `DROP TABLE posting_briefs; PRAGMA user_version = 25;`
  (the web and the worker refuse a schema that isn't theirs). The older app works with the new server,
  and the new app with the older server (then an applied job's page opens only while the
  ad is still in the Feed's reach, and without "In short").
- 2026-12-17 19:44: deployed (`724c763`); all 63 texts written by 19:51; checked on the phone
  with app `afe74e9`.
