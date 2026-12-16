# job-finder: usage guide

> Moved here from the README on 2026-10-22. Parts predate phase 8 (several sources,
> `sources.toml`, the place filter): see `CLAUDE.md` and `docs/roadmap.md` for the current state.

A personal job-search tool for Hungary. Every morning it reads the job sites you
choose (for now: [profession.hu](https://www.profession.hu)) for **your own saved
searches**, stores new ads in a local SQLite database without duplicates, and warns
you when collection looks broken.

It then opens each new ad once and has Claude read it into structured facts
(work mode, places, required vs preferred languages, education and skills, years of
experience), and ranks the jobs by **your own preferences**, with a reason for every
point. This is phase 1–6 of a larger design (`docs/design.md`): later phases add a phone
swipe feed and AI-tailored CVs.

## How it behaves on the site

- Honest user-agent: `job-finder/<version> (+https://github.com/Tardosakan/job-finder)`.
- At least 5 seconds between requests, 2 result pages per saved search by default
  (maximum 5), one run a day.
- Only your saved searches are fetched; never the whole site.
- If the site answers 403 or 429, it stops asking for the rest of the run.
- Ads are stored privately; nothing is republished.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
git clone https://github.com/Tardosakan/job-finder.git ~/projects/job-finder
cd ~/projects/job-finder
uv sync                               # create .venv with the locked dependencies
uv run job-finder init --example      # create job-finder.db and add example IT searches
uv run job-finder search list
```

Manage searches:

```bash
uv run job-finder search add "rendszergazda" --pages 2
uv run job-finder search remove 3
```

Run once by hand and look at the result:

```bash
uv run job-finder collect             # ~5 s per page, so a few minutes for 12 searches
uv run job-finder runs --limit 3      # status, counts and problems of recent runs
uv run job-finder jobs --limit 20     # newest jobs first
```

Optional settings go in a `.env` file next to `pyproject.toml` (never committed):

```bash
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...   # alert when a run is not ok
JOB_FINDER_DB=job-finder.db
JOB_FINDER_LOG_DIR=logs
JOB_FINDER_REQUEST_INTERVAL=5        # seconds between requests; values below 5 are refused
```

## Accounts

One account is one person: their own preferences, saved searches, feed and swipes.
Collecting is shared (each ad is collected and read once), ranking is per account. The
phone's Tailscale login picks the account, so every person needs a login before the web
app lets them in.

```bash
uv run job-finder account list                          # name, login, daily limit, today's spend
uv run job-finder account login default you@example.com # the login that opens your account
uv run job-finder account add anna --login anna@example.com
uv run job-finder account limit anna 1                  # anna's AI work: at most $1 a day
uv run job-finder account limit anna --default          # back to the default
uv run job-finder --account anna prefs import annas-preferences.toml
uv run job-finder --account anna ranked                 # anna's feed
```

Without `--account`, commands use `default`. `--account` goes before the command.

## Master CV

The master CV is the set of facts every tailored CV is checked against (phase 9b). On
the phone: **Me → Master CV → Upload CV (PDF)** (the Android app: **Me → Master CV →
Upload a new CV**; its sections open one at a time, a tap on a field edits it, Back
returns to Me). The PDF must have a text layer (the one
your word processor saves; a scan is refused), at most 10 pages and 5 MB.

The worker reads it (about a minute) into a draft: check the highlighted fields (the
reader was unsure, or a date doesn't add up), correct anything wrong, then **Approve**.
Approving deletes the uploaded PDF and starts the other language (Hungarian ↔ English);
check that draft once and approve it too. A renamed skill in the translation is
highlighted: tool names should stay as they are.

```bash
uv run job-finder worker          # runs the queue; on the Asus the worker unit does this
uv run job-finder worker --once   # until the queue is empty (testing)
uv run job-finder usage           # what the AI cost, CV calls included
```

The worker needs `ANTHROPIC_API_KEY`. Its spending is capped per calendar month
(`JOB_FINDER_AI_MONTHLY_CAP_USD`, default 5): above it, requests are refused and the page
says so. Each account also has a daily limit (`JOB_FINDER_AI_DAILY_LIMIT_USD`, default
0.50, or its own from `account limit`): above it, that account's requests are refused
until midnight. Reading a CV once costs about $0.05–0.20.

## Tailored CV

With an approved master CV, a **like** starts a CV for that job (turn it off in **Me**;
then Saved has "Make CV"). The worker writes it in the language the ad asks for, else the
ad's own language, so both master CVs should be approved. The ad must be long enough and
read (facts); otherwise Saved says why. About $0.03 a CV.

**Saved → Check CV** opens the check screen:

- 🔴 **Not in your CV**: a tool, number or name the master CV doesn't have. Remove it;
  Approve stays off while one is left.
- 🟡 **Check**: wording that changed or got broader ("was: …"). Confirm it or edit it.
- Edit any text field; it is checked again at once. Facts (titles, employers, dates,
  levels) come from the master CV and can't be edited here.
- The checks see tools, numbers and names, not ordinary words: read the summary too.

**Approve** makes the PDF (a few seconds); **Open PDF** opens it. "Mark applied" on Saved
keeps the CV as sent. A CV not sent is deleted after 30 days, or when the job closes.
The line under your name is the job's title (shortened: no "(m/f/d)", no city).

**Applied by email:** profession.hu sends "Jelentkezés sikeresen elküldve <job> állásra"
to your own inbox when you apply. Forward it to the alerts inbox and the next collect
marks that liked job applied (the same as tapping "Mark applied", with the email's date).
Once, in your personal Gmail: **Settings → Forwarding and POP/IMAP → Add a forwarding
address** (the alerts address; Gmail sends a code there, which you enter back), then a
filter `from:noreply@profession.hu subject:"Jelentkezés sikeresen elküldve"` → **Forward
to** the alerts address. In `sources.toml`, give your account the address the email
goes to: `email = "you@gmail.com"` under `[profiles.<account>]`. The email names the
job by title and company only: when none or two of your open likes have both, nothing
is marked (tap it yourself).

**In the Android app:** each Saved row has a small CV icon in its corner (being made,
ready to check, approved, failed) and one button (Make CV, Check CV, View CV, Try again).
A notification says when a CV is ready or failed (the app looks every 15 minutes and
when it opens); a tap opens it. To apply, pick the file on the job site: **Job Finder**
is in Android's file picker, with one "Company – Role.pdf" per approved CV of a job not
yet applied to. The PDF is fetched from the Asus when picked and deleted from the phone
when the site has read it, so Tailscale must be on.

**Photo:** **Me → CV → Photo → Edit** picks a picture (gallery or camera); its centre
is cropped to a square and shrunk on the phone. In the Android app, **Me → Photo →
Choose photo** shows a crop step: drag and pinch until the circle holds what you want,
then **Use photo**. CVs made from then on have it in the
round slot; PDFs already made keep theirs. **Remove** goes back to no photo.

The section order and page limit per role family, extra banned phrases and lead words go
in an optional `cv-style.toml` (`cp cv-style.example.toml cv-style.toml`; path in
`JOB_FINDER_CV_STYLE`).

## Reading the ads

After the searches, `collect` reads the new ads (skip with `--no-enrich`):

1. Same-site reposts (same title, company and place within 3 days) are marked as
   duplicates and not read again.
2. Each remaining new ad page is fetched once, at most 500 per run
   (`JOB_FINDER_MAX_DETAILS`), with the same 5-second spacing. Ads first seen more than
   14 days ago (`JOB_FINDER_DETAIL_DAYS`) are not fetched. A removed ad (404/410, or a
   redirect to a search listing, which is how profession.hu answers for expired ads) is
   marked closed; an unreadable page is tried again on up to two later days.
3. With `ANTHROPIC_API_KEY` set in `.env`, Claude Haiku (`claude-haiku-5-5`, change with
   `JOB_FINDER_EXTRACT_MODEL`) reads each ad's text into structured facts. Only the
   public ad text is sent to the Anthropic API. An invalid answer is retried once; API
   errors leave the ad for the next run. Without a key, ranking uses the card fields.

```bash
ANTHROPIC_API_KEY=sk-ant-...             # in .env, never committed
uv run job-finder enrich --limit 5       # read up to 5 unread ads now
uv run job-finder show 42                # one job: card, ad text, AI facts
uv run job-finder enrich --retry-failed  # let the AI try failed ads again
uv run job-finder enrich --refetch-ads   # fetch ad pages again, e.g. after a parser fix
uv run job-finder usage                  # AI calls, tokens and estimated cost per day
```

The AI gets the ad text plus the ad page's own fields (town and county, experience
band, education, the card's location and requirements), so facts the text leaves out
still come through. Each answer is stored with its prompt version (`PROMPT_VERSION` in
`src/job_finder/extract/ai.py`). Changing the prompt means bumping that version: the next
`enrich` reads every open ad again (about $0.07 per 100 ads on Haiku), and until an ad is
re-read its older facts stay in use.

A typical ad costs a fraction of a US cent to read (about 2,000 input and a few
hundred output tokens on Haiku).

## Preferences and ranking

```bash
uv run job-finder ranked                 # active jobs, best first, with reasons
uv run job-finder ranked --hidden        # the hidden pile, and why each job is in it
uv run job-finder show 42                # one job, including its ranking
```

```
   +7  #42  IT Ügyfélszolgálati munkatárs - Példa Zrt. · Budapest · posted 2026-10-15
         +4 my skills: linux, sql · +3 entry level   [facts: ai]
         https://www.profession.hu/allas/...
```

Preferences live in a TOML file. Keep yours in `my-preferences.toml` next to
`pyproject.toml`: it is git-ignored, so your weights stay private. Start from the example:

```bash
cp src/job_finder/examples/it_support_preferences.toml my-preferences.toml
uv run job-finder prefs import my-preferences.toml
uv run job-finder prefs list
```

**To change a weight:** edit the `weight = ...` line of that preference in
`my-preferences.toml`, save, and run `uv run job-finder prefs import my-preferences.toml`
again, then `uv run job-finder ranked` to see the effect. An import **replaces all**
preferences with the ones in the file: a preference you delete from the file is gone, and
the whole file is checked first, so a typo changes nothing in the database.
`prefs disable <id>` / `prefs enable <id>` switch one preference for a quick try, but the
next import resets it; to switch one off for good, write `enabled = false` in the file.
The jobs picked in the app's My searches are not preferences: an import leaves them as
they are. They replaced Filters' job types on 2026-11-18; a file's `role_families` rule
still works, but its +3/-8 adds to the picked jobs' own (`jobs migrate` warns about it).

**An account with a filters form** (the Filters screen in the app) gets its rules from the
form on every save, so `prefs import`, `prefs enable` and `prefs disable` are refused for
it: the filters for that account are set in the app. `prefs list` still works. A
`prefs import` on an account without a form marks its filters as confirmed.

**To turn an account's existing rules into a form** (done once, for an account that was
set up with a TOML file):

```bash
uv run job-finder --account anna filters convert           # dry run: shows, saves nothing
uv run job-finder --account anna filters convert --write   # saves the form as confirmed
```

It reads the enabled rules, prints the form, lists every rule the form has no place for
(these are dropped on `--write`) and every kept rule whose points change (old -> new).
`--write` replaces the account's rules with the form's. On an account that already has a
form, both are refused.

Each `[[preference]]` has a `label`, a `group` (location, experience, language, job_type,
category, skill, salary, other), an `action` and one kind of match:

| action | effect |
|---|---|
| `boost` | `+weight` (default 1) |
| `push_down` | `-weight` |
| `hide` | moves the job to the hidden pile (its score is still shown there) |

```toml
[[preference]]                 # words in job fields
label = "my skills"
group = "skill"
action = "boost"
weight = 2
per_term = true                # weight counts once per word found
keywords = ["linux", "sql", "hálózat*", "biztonság*"]   # "word*" = any word starting with it
unless = ["biztonsági őr*"]    # blanked out first: a security guard is not IT security
in = ["title", "description", "skills_required", "skills_preferred", "tags"]

[[preference]]                 # a fact read from the ad (or from the card without AI)
label = "degree required"
group = "experience"
action = "push_down"
weight = 3
field = "education_required"   # also: min_years_experience, entry_level_ok, student_job,
op = "=="                      #   education_preferred, work_mode, salary_shown
value = "degree"               # ops: == != >= <= in

[[preference]]                 # languages outside the list
label = "other language required"
group = "language"
action = "hide"
languages_allowed = ["hungarian", "english"]   # required_only = false: also "nice to have"

[[preference]]                 # where the job is; negate = true turns "inside" into "outside"
label = "outside Budapest and Pest"
group = "location"
action = "hide"
negate = true
area_settlements = ["Budapest"]
area_counties = ["Budapest", "Pest"]
include_remote = true          # remote jobs count as inside
```

Keywords match whole words, ignoring case but not accents (`vezető` does not match
*vezetői*, `sql` does not match *MSSQL*); a hyphenated suffix is fine (`SQL-t`). Text
fields for `in`: title, company, categories, tags, card, description, skills_required,
skills_preferred, key_tasks, job_type, qualifications_required, qualifications_preferred. `on_card = true` (hide only, keywords only in title,
company or categories) hides a job straight from its search card, so its ad is never
fetched. A job whose place or fact is unknown is never hidden by a rule that needs it.

profession.hu's ad text often runs list items together ("feldolgozásaHelpdesk"), so
`description` is also searched with those items split apart. `skills_required`,
`skills_preferred` and `key_tasks` come from the AI and are clean; `key_tasks` is written
in Hungarian, so it lets Hungarian keywords (`hardver*`) match English ads ("hardware").

## Daily schedule and backups (systemd timers)

job-finder runs this way on an old Asus laptop (Linux Mint) at home: since 2026-10-19 the
Asus is the only copy that collects.

System timers, all running as your normal user (`User=` in the units): a database backup
at 00:30, then the night collect at 01:00 (`collect --night`: its profession.hu searches
are spread to end by 05:30, then the ad pages and the AI reads), and a restore drill on
the 1st of the month at 00:45 (`docs/restore.md`). The units expect the project in
`/srv/job-finder`, uv in `/usr/local/bin` and backups in `/srv/job-finder-backups`,
outside the home folder, which may be encrypted and locked until you log in. The
step-by-step setup is in `docs/plan-deploy-asus.md`. Edit `User=`/`Group=` if your user
name isn't `tardos`.

```bash
sudo cp deploy/systemd/job-finder*.service deploy/systemd/job-finder*.timer /etc/systemd/system/
sudo systemctl daemon-reload          # make systemd read the new unit files
sudo systemctl enable --now job-finder.timer job-finder-backup.timer   # now and at every boot
systemctl list-timers 'job-finder*'   # shows the next runs
```

- Run the collect now: `sudo systemctl start job-finder.service`
- Read its output: `journalctl -u job-finder -n 50 --no-pager`
- Full log: `logs/job-finder.log` (rotated at 1 MB, 5 files kept)

`Persistent=true` means a run missed because the laptop was off happens at the next boot.
The units are hardened (`ProtectHome=yes`, `ProtectSystem=strict`, ...), so they can only
write to the project, backup and uv folders.

### Backups

```bash
uv run job-finder backup                     # ~/job-finder-backups/job-finder-YYYY-MM-DD.db (or JOB_FINDER_BACKUP_DIR)
uv run job-finder backup --dir /mnt/usb --keep 30
```

A backup uses SQLite's online backup API, so it is safe while a collect is running (a
plain file copy can miss data still in the `-wal` file). Each backup is one
self-contained, checked file. The newest 14 are kept (`JOB_FINDER_BACKUP_KEEP`), and the
folder can be changed with `JOB_FINDER_BACKUP_DIR`. A failed backup exits with code 1 and
sends the Discord alert. The backups live on the same disk: copy the folder elsewhere now
and then.

To restore: stop both timers, move `job-finder.db` aside, delete `job-finder.db-wal` and
`job-finder.db-shm`, copy a backup to `job-finder.db`, and start the timers again.

## Health check

Each run is checked so a broken scraper never looks like a quiet morning. The ad step
adds its own checks: ad pages refused (failed), 3 or more ad pages unreadable and over
20% of them (failed), AI extraction stopped, e.g. a rejected key (failed), no API key
(warning), more than half of the ads not read by the AI (warning). A run is
**failed** when there are no saved searches, the site blocks us, every search returns
pages without job cards (the layout probably changed), or more than 20% of cards fail to
parse. It is a **warning** when a single search fails or comes back empty, or when every
search has no results. `collect` exits with code 1 on a failed run.

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run pyright
```

Tests never touch the network: HTML fixtures in `tests/fixtures/` are anonymised copies
of the site's markup.

## Limitations

- One source (profession.hu). The parser depends on its HTML; when that changes, the
  health check reports it and the parser needs an update.
- Saved searches are keywords only (no region or category filter yet).
- Location preferences match settlements and counties; distance from a point and a
  shared category list from the design are not built yet.
- profession.hu terms of use: checked on <date> — see `docs/plan-phase-1-4.md`, Task 1.
