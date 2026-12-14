# job-finder

[![CI](https://github.com/Tardosakan/job-finder/actions/workflows/ci.yml/badge.svg)](https://github.com/Tardosakan/job-finder/actions/workflows/ci.yml)

I'm a business administration student moving into IT and cybersecurity.
Searching for entry-level jobs meant checking several sites every day,
reading every ad, and then rewriting my CV and a cover letter for each
application, which took hours a week. So I built a tool that does the
searching and sorting for me.

Every morning it collects new jobs from several sources, reads each ad
with AI, ranks them by my own preferences, and puts them on my phone as
cards I can swipe. It runs on an old laptop at home that I set up as a
hardened server, reachable only through my own private network. Building
it taught me as much about security decisions as about code: least
privilege, checking a site's terms before collecting its data, and making
failures loud instead of silent.

<p align="center">
  <img src="docs/img/phone-app.png" width="900"
       alt="The Android app: a job card in the feed, the job's detail with why it ranks high, one-tap apply, and a tailored CV">
</p>

*Made-up sample data, from left to right: a job card in the feed, the job's detail with
why it ranks high, one-tap apply (the answers ready to copy), and the CV tailored to the
job.*

**At a glance**

- Python 3.12, SQLite, FastAPI + Jinja2 + plain JavaScript (an installable PWA), the
  Claude API (Haiku reads the ads, Opus or Sonnet writes the tailored CVs), systemd for scheduling,
  Tailscale for access.
- A native Android app in Kotlin + Jetpack Compose over the server's JSON API
  ([`job-finder-android`](https://github.com/Tardosakan/job-finder-android)).
- Deployed in October 2026 and in daily use since.
- 20,000+ lines of Python and 2,800 tests that never touch the network.
- Lint, format, type-check (pyright) and tests must all be clean before every commit.
- Each phase was planned in writing before any code: see [`docs/`](docs/).

## What it does

```
sources → collect → place filter → dedup → AI reads each ad → rank → phone: swipe
(nightly, 01:00)                                                       like / pass / save
```

1. **Collect.** Each source is an adapter that can be switched on or off in a config
   file: job-alert emails in a dedicated mailbox, public job APIs of applicant tracking
   systems (Greenhouse, Lever, Workable, Teamtailor), and saved searches on profession.hu.
2. **Filter and deduplicate.** Jobs outside the countries I want are dropped before
   they are stored. The same job seen twice on one site, or on two different sites, is
   merged into one.
3. **Read.** Claude Haiku turns each new ad into facts: work mode, places, required and
   preferred languages, education, skills, years of experience, whether it's entry
   level. A typical ad costs a fraction of a US cent.
4. **Rank.** Each profile's preferences (boost, push down, or hide, by keyword or by
   fact) include the job types I want, so a payroll job doesn't rank high on "entry
   level" alone, and an ad open for months slowly sinks. Every score comes with its
   reasons, e.g. `+4 my skills: linux, sql · +3 entry level · -2 seen since 2026-09-07`.
   The everyday settings (where, job types, my level, languages, titles to hide) are a
   **Filters** form in the app, pre-filled from my CV.
5. **Swipe.** The phone app shows the best jobs first, or the nearest (straight-line
   distance from my home town). Swipe right to save, left to pass, tap for details. A
   report compares my swipes with the ranking, so I can see where the preferences are
   wrong.
6. **Watch itself.** A health check after each run turns "zero new jobs" into a warning
   or a failure when it really means "the site changed" or "the mailbox stopped
   receiving", and sends a Discord alert.
7. **Tailor the CV.** I upload my CV once as a PDF; the AI reads it into a master CV in
   Hungarian and English, marks what it is unsure of, and I review and approve it. For a
   saved job, one tap makes a CV for that ad as a PDF. It may only reorder, reword,
   emphasise or leave out facts from the master CV, never add one, and my contact
   details are never sent to the AI.
8. **Track applications.** When the job site's "application sent" email arrives, the
   job is marked applied in the app.

Each Tailscale login is its own **account**, with its own profile, swipes and CV, so
the server can serve more than one person without any of them seeing the others' data.

<p align="center">
  <img src="docs/img/phone-saved-filters.png" width="600"
       alt="The Android app: the Saved list with CV and applied states, and the Filters form filled in from the CV">
</p>

*Saved (left): liked and hand-added jobs, each with its CV and applied state. Filters
(right): the everyday settings, filled in from the CV. Made-up sample data.*

## Architecture

```
            ┌──────────────────── home laptop (Linux Mint) ─────────────────────┐
            │                                                                   │
 IMAP  ───▶ │  job-finder.timer 01:00 ─▶ collect ─▶ enrich ─▶ SQLite (WAL)       │
 ATS APIs ─▶│  (system unit, hardened)    adapters   AI facts   /srv/.../data    │
 job site ─▶│                                                     ▲              │
            │  job-finder-backup.timer 00:30 ─▶ online backup ────┤              │
            │                                                     │ read +       │
            │  job-finder-web (127.0.0.1 only, no outbound net) ──┤ swipes       │
            │          ▲                                          │ CV requests  │
            │          │       job-finder-worker ─▶ AI (CVs) ─────┘              │
            │   tailscale serve (HTTPS, adds the user's login header)            │
            └──────────┼────────────────────────────────────────────────────────┘
                       │ private tailnet (WireGuard)
             phone (Android app or installed PWA)
```

| Part | Where | What it does |
|---|---|---|
| Source adapters | `src/job_finder/sources/` | One module per source, found through a registry; each declares its terms-of-use status. Nothing else imports an adapter, so deleting one leaves a working app (a test enforces it). |
| Database | `src/job_finder/db/` | SQLite with numbered SQL migrations, upserts by `(source, id)`, cross-source duplicate groups, swipes with a snapshot of the ranking at swipe time. |
| AI facts | `src/job_finder/extract/` | A strict JSON schema (pydantic) for the model's answer, one retry on an invalid answer, token use logged, a prompt version stored with every answer. |
| Ranking | `src/job_finder/rank/` | Computed on read, never stored. Hungarian-aware keyword matching (word stems, accents, suffixes like `SQL-t`). |
| Web app | `src/job_finder/web/` | The phone PWA and the JSON API the Android app uses. Read-only database connection for GETs; each account sees only its own data; never imports the AI or collection code (a test enforces it). |
| CV worker | `src/job_finder/worker.py`, `src/job_finder/cv/` | The web app only queues a request row; this separate process reads the CV PDF, calls the AI, checks the answer against the master CV, and renders the PDF. A monthly cost cap refuses requests above it. |
| Operations | `deploy/systemd/` | Hardened system units (collect, web, worker, backup, restore drill), each alerting on failure. A `Dockerfile` and `compose.yaml` copy the same rules for trying it elsewhere ([`docs/docker.md`](docs/docker.md)). |

## Decisions and problems I solved

### The encrypted home folder: redesigning the deployment

The first plan used systemd *user* units in my home folder. Before deploying, I
checked the laptop and found the home folder was encrypted with eCryptfs: it is only
unlocked after a password login at the keyboard. After a reboot, the code, the
database, the secrets and even the alert webhook would have been unreadable, so the
jobs would have failed silently, without even being able to alert.

I moved everything to `/srv/job-finder` with *system* units and a uv install outside
the home folder, and moved SSH's authorized keys to `/etc/ssh/authorized_keys/`, so
remote logins work while the home folder is still locked. A reboot test confirmed it:
the timers and the phone app came back, and SSH worked, with nobody logged in. The
trade-off is written down as an accepted risk: the data
under `/srv` is not encrypted at rest (folder mode 750, secrets 600; the laptop stays
at home, and the keys to revoke if it's lost are listed).

### Least-privilege systemd units

Each unit gets only what it needs:

- `ProtectSystem=strict` and `ProtectHome=yes`: the whole filesystem is read-only;
  `ReadWritePaths` opens only the folders the unit writes to.
- The web unit can write only to the database folder, and has **no outbound network**
  (`IPAddressDeny=any`): even a bug in the web app can't call the AI API or a job site.
- `NoNewPrivileges=yes`, `PrivateTmp=yes`, a non-root user, and an `OnFailure=` alert
  unit on all three.
- A test checks the web unit's loopback address and hardening, so they can't be
  dropped by accident.

### Tailscale instead of open ports

The web app listens on `127.0.0.1` only, and the CLI refuses any other host.
`tailscale serve` publishes it with HTTPS to my own devices on the tailnet: no port
forwarding on the router, nothing reachable from the internet. Every request must carry
the `Tailscale-User-Login` header of a login that belongs to an account, and the check fails
closed: a missing header, a wrong login or a missing setting all mean no access.

### CSRF, and the rule that was too strict

Tailscale adds the login header to *every* request from my phone's browser, including
one that another website triggers. That makes the app open to cross-site request
forgery, so I added two layers: every POST must be JSON (which a cross-site form can't
send without a CORS preflight the app never answers), and a POST marked
`Sec-Fetch-Site: cross-site` is refused.

My first version refused cross-site *GETs* too. After deploying, the installed PWA
showed "Not allowed from another site" on its first load: opening it from the home
screen icon arrived marked cross-site. The fix kept the protection where it matters:
GETs never write, so they are allowed, and every response now carries
`Content-Security-Policy: frame-ancestors 'none'` and `X-Frame-Options: DENY`, so no
other site can load the app in a frame and trick a tap (clickjacking). Each case has a
test.

### Reading the terms: profession.hu forbids scraping

The project started as a collector for profession.hu, the largest Hungarian job board.
When I planned more sources, I read each site's terms of use and robots.txt. Section
VI.1 of profession.hu's terms explicitly forbids scripts and robots that collect its
data. I recorded the finding with a source table covering the other Hungarian boards and
the ATS platforms (in [`docs/roadmap.md`](docs/roadmap.md) §4.3), and changed the design:

- Every source became an adapter that **declares its terms status in code**
  (`"official public API"`, `"own inbox"`, `"forbidden by ÁSZF VI.1"`).
- A source marked forbidden is **off by default**. Turning it on is an explicit choice
  in the config, and every run logs which sources ran under which terms.
- Clean routes came first: job-alert emails (the site used as intended) and the
  public job APIs that ATS vendors publish for exactly this use.

The off switch makes the choice visible; it doesn't make scraping allowed. The
profession.hu adapter is still on in my own config, as my own choice, until I've
checked that the alert emails cover it.

### An alerts-only mailbox, with a DKIM check

Job sites email new jobs matching a saved alert. The app reads these over IMAP from a
separate mailbox that holds only job alerts, so its app password can never reach my
personal mail. The password lives only in `.env` on the laptop.

An email is easy to fake, so a matching sender address isn't enough. The app also
reads the receiving server's `Authentication-Results` header and accepts an alert
only when DKIM passed for the job site's own domain. Anything else stays in the inbox
and is reported once as a warning, never parsed. Processed emails are moved to a
`done` label, and a mailbox that stays silent for a few days raises a warning, so a
broken forwarding rule doesn't look like a quiet week.

### The place filter

The ATS feeds are global: one company's board can list hundreds of jobs in other
countries (the first run with them dropped 1,317 jobs as outside the filter). Each
adapter now states a job's place in one shared shape (countries, text, remote flag),
and each profile's place rule decides **keep**, **drop** or **unclear** before
anything is stored. "Remote" with no region is kept but marked as unclear, rather than
guessed either way.

### Code I wrote myself

I planned and reviewed the whole project with an AI coding assistant (Claude Code),
and wrote these myself where the rule was my own judgement:

- `place_verdict()` in `src/job_finder/sources/places.py`: what the place filter keeps,
  drops or marks unclear.
- `_block_fields()` in `src/job_finder/sources/profession_alert.py`: reading the place
  and salary from an alert email's rows by their icons, not by their position.
- `mismatches()` in `src/job_finder/rank/report.py`: sorting my swipes into rescues,
  high-score passes and low-score likes, the report that shows where the ranking is
  wrong.
- `_role_family()` in `src/job_finder/rank/ranker.py`: whether a job's type, as the AI
  read it, is one I want, and when to stay neutral.
- `ad_age()` in `src/job_finder/rank/ranker.py`: which date says how old an ad is,
  without punishing an ad whose date is unsure.
- `parse_card_salary()` in `src/job_finder/web/display.py`: turning the site's salary
  text (`Br. 600e - 700e Ft havi bér`) into numbers, gross or net, per month or hour.
- In the Android app (Kotlin): `greeting()`, `signOf()`, `signed()` and `baseUrl()`.

## The engineering checklist, mapped to the code

The usual list for a web service, and where each item lives here. What is left out is
left out on purpose, with the reason. The full security pass is written up in
[`docs/security-review.md`](docs/security-review.md). Code paths are under `src/job_finder/`.

| Item | Here | Where |
|---|---|---|
| Authentication | The Tailscale login, one account per login; no passwords, no sessions | `web/app.py` (`_checked`), `job-finder account login` |
| Authorization | Each account sees only its own rows; tests ask for another account's ids and get 404 | `db/`, `tests/test_added_web.py` |
| CSRF, clickjacking | JSON-only POSTs, `Sec-Fetch-Site` check, `frame-ancestors 'none'`, `X-Frame-Options: DENY` | `web/app.py` |
| Security headers | `nosniff`, `Referrer-Policy: same-origin` | `web/app.py` |
| Input validation | pydantic models for every request body and every AI answer | `web/`, `extract/facts.py` |
| Upload limits | CV PDF 5 MB and 10 pages, photo 1 MB | `web/cv.py`, `cv/pdf.py`, `cv/photo.py` |
| Least privilege | Read-only database connection for GETs; hardened systemd units; the web unit has no outbound network | `web/app.py` (`reading()`), `deploy/systemd/` |
| Database | SQLite in WAL mode, numbered migrations (only the CLI migrates), indexes for the queue and the per-account lookups | `db/migrations/` |
| Backups and recovery | Nightly online backup, a monthly restore drill that opens the newest backup and compares counts | `backup.py`, [`docs/restore.md`](docs/restore.md) |
| Background jobs | The web app only queues AI work in `ai_requests`; a separate worker does it | `worker.py` |
| Cost control | A monthly cap for the server and a daily limit per account | `worker.py`, `costs.py` |
| Logging and alerts | JSON log lines (`JOB_FINDER_LOG_FORMAT=json`), `OnFailure=` alerts on every unit, a health check after each run | `logging_setup.py`, `deploy/systemd/` |
| Polite fetching | An honest User-Agent, at least 5 s between requests | `http.py` (`PoliteFetcher`) |
| API documentation | OpenAPI 3.1, made from the routes; a test fails when it falls behind | [`docs/api/openapi.json`](docs/api/openapi.json) |
| Versioning | Semantic versions as git tags, a changelog | [`CHANGELOG.md`](CHANGELOG.md) |
| CI | Five checks, end-to-end tests in Chromium and WebKit, performance limits, the Docker build on every push; `pip-audit` on every push and every Monday; Dependabot | [`.github/`](.github/) |
| Containers | A `Dockerfile` and `compose.yaml` with the units' rules (non-root, read-only, no capabilities, reachable only through `tailscale serve`) | [`docs/docker.md`](docs/docker.md) |

**Left out on purpose:**

- **Passwords, sign-up, password reset:** identity is the Tailscale login, already
  proven by the device's WireGuard key. There is nothing in the app to steal or
  brute-force.
- **SSRF protection for user links:** there are no user links to fetch. "Add a job"
  takes the ad's text; a pasted link is only stored.
- **Load balancing, replicas, a CDN, an API gateway, distributed tracing:** one server
  and one SQLite file serve a handful of people. In the load test, 20 phones at
  once all got their feed within 11 s, far beyond the need.
- **A public endpoint, TLS certificates of my own:** `tailscale serve` provides HTTPS
  inside the tailnet; nothing is published to the internet.

## Testing

Every push runs on GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):
first the five checks (tests, lint, format, types, JavaScript syntax), then the
end-to-end and performance tests. The badge at the top shows the latest result. No test
touches a job site, the AI, a real mailbox or my real data: every job, email and account
in them is made up.

| Kind | What it covers here | Command |
|---|---|---|
| **Unit** | One function on its own, with made-up input: `countries_in("Shenzhen, China")` must find China, so the place filter drops the job. | `uv run pytest -m unit` |
| **Integration** | Real parts together: a real SQLite file, the real FastAPI app answering a request, the CLI as a process. | `uv run pytest -m integration` |
| **End-to-end** | The whole app as its user drives it. A real browser at phone size opens the feed, swipes a card right and finds the job in Saved; and a job-alert email goes through the daily collect and comes out ranked. | `uv run pytest tests/e2e -m e2e` |
| **Performance** | Speed limits on 10,000 made-up jobs: ranking them, and the feed request. | `uv run pytest tests/performance -m performance` |

`uv run pytest` runs the unit and integration tests (about 2,800, in under a
minute). Each test is labelled unit or integration automatically
([`tests/kinds.py`](tests/kinds.py)): a test that uses a real database, the web app or
another process is integration. The browser tests use
[Playwright](https://playwright.dev/python/) (run `uv run playwright install chromium`
once).

**Performance limits.** Each limit is about three times the mean time GitHub's machine
measured: loose enough not to fail at random, tight enough to catch a change that makes
ranking or the feed several times slower
([`tests/performance/test_speed.py`](tests/performance/test_speed.py)):

- ranking 10,000 jobs: limit 2 s (GitHub's mean 0.55 s)
- the feed request over 10,000 jobs: limit 2.5 s (GitHub's mean 0.65 s)

**Load test, by hand.** [Locust](https://locust.io/) plays several phones opening the feed
at once ([`tests/performance/locustfile.py`](tests/performance/locustfile.py), with the
commands). It runs by hand, not in CI: timings on shared machines vary too much to pass
or fail on. Its first run found something: one phone gets the feed in under a second,
but requests at the same time slow each other down far more than they should (four at
once took 13 s each). The cause: Python's sqlite3 lets go of the GIL on every row and
takes it back, so feeds read in threads at once fought over it row by row. The web app
now ranks one feed at a time, and four phones at once went from 13 s to 1.3 s.

## Running it yourself

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
git clone https://github.com/Tardosakan/job-finder.git
cd job-finder
uv sync
cp sources.example.toml sources.toml           # choose sources (none run without it)
uv run job-finder init --example               # database + an example profile
uv run job-finder collect                      # collect, read and store new ads
uv run job-finder ranked                       # best jobs first, with reasons
uv run pytest                                  # 2,800 tests, no network
```

The full usage guide (preferences, health checks, backups, the systemd timers) is in
[`docs/usage.md`](docs/usage.md); the server setup is in
[`docs/plan-deploy-asus.md`](docs/plan-deploy-asus.md).

## Limitations and what's next

- Accounts are added from the command line (`job-finder account login`); there is no
  sign-up, on purpose: only people on my tailnet can reach the app.
- The app will never send an application itself. Cover letters are left for later:
  most employers I apply to don't ask for one.
- Distance is a straight line from the home town, not travel time.
- A job found elsewhere is added by pasting the whole ad (Saved → "Add a job"); the app
  doesn't fetch shared links, since sites like LinkedIn show an ad only after a login.
- Next: testers on iPhones (the web app), more sources and more notifications
  ([`docs/roadmap.md`](docs/roadmap.md) §8).
- The AI prompt and the example profile still lean towards IT; the app is meant to work
  for any field.
- Cross-source dedup matches titles word for word, so an English and a Hungarian title
  for the same job stay two cards.
- I'm not a lawyer: the terms findings record what the documents say, not legal advice.

## Data credits

- Settlement names and counties: the KSH settlement list (Helységnévtár, 2025),
  Hungarian Central Statistical Office.
- Coordinates: [GeoNames](https://www.geonames.org/), CC BY 4.0. Both were joined into
  `src/job_finder/data/hu_towns.csv` by `scripts/build_towns.py`.
