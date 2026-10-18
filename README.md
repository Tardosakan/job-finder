# job-finder

A personal job-search tool for Hungary. Every morning it reads the job sites you
choose (for now: [profession.hu](https://www.profession.hu)) for **your own saved
searches**, stores new ads in a local SQLite database without duplicates, and warns
you when collection looks broken.

It then opens each new ad once and has Claude read it into structured facts
(work mode, places, required vs preferred languages, education and skills, years of
experience). This is phase 1–5 of a larger design (`docs/design.md`): later phases add
your own ranking preferences, a phone swipe feed and AI-tailored CVs.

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

## Reading the ads

After the searches, `collect` reads the new ads (skip with `--no-enrich`):

1. Same-site reposts (same title, company and place within 3 days) are marked as
   duplicates and not read again.
2. Each remaining new ad page is fetched once, at most 150 per run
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
uv run job-finder usage                  # AI calls, tokens and estimated cost per day
```

A typical ad costs a fraction of a US cent to read (about 2,000 input and a few
hundred output tokens on Haiku).

## Daily schedule (systemd user timer)

```bash
mkdir -p ~/.config/systemd/user
cp deploy/systemd/job-finder.* ~/.config/systemd/user/
command -v uv                         # if not ~/.local/bin/uv, edit ExecStart in the .service file
systemctl --user daemon-reload        # make systemd read the new unit files
systemctl --user enable --now job-finder.timer   # start the timer now and at every boot
loginctl enable-linger "$USER"        # let your timers run even when you are not logged in
systemctl --user list-timers job-finder.timer    # shows the next run (07:00–07:10)
```

- Run it right now: `systemctl --user start job-finder.service`
- Read its output: `journalctl --user -u job-finder -n 50 --no-pager`
- Full log: `logs/job-finder.log`

`Persistent=true` means a run missed because the laptop was off happens at the next boot.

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
- profession.hu terms of use: checked on <date> — see `docs/plan-phase-1-4.md`, Task 1.
