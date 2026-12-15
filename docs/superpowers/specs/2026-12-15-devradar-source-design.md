# Dev Radar as a job source: design

Status: approved and built 2026-12-15 ("yes build dev radar now").

## Why

The Feed depends almost fully on profession.hu. The author wants to see more jobs from
more sites. Dev Radar (devradar.hu) is the first: a Hungarian IT job site, 750 jobs in
Hungary on 2026-12-15, with a free official interface for programs (no key). It carries
employers with no public feed the app can follow (Bosch, Roche, OTP).

## Goals

- New Dev Radar jobs in Hungary arrive every night as normal cards, read and ranked like
  the others. Nothing changes on the phone.
- The same job on profession.hu or a followed board stays one card where today's
  duplicate rule matches it.

Not goals: other countries, Dev Radar's own pay statistics, other new sites.
Must not happen: reading its web pages (robots.txt closes the filtered job lists, and
they answered 503 with a pointer to the interface), hiding who we are, or pushing
profession.hu ads out of the night's reading for weeks.

## What was checked (2026-12-15)

- Interface: JSON-RPC POST to `https://devradar.hu/mcp`, tools `search_jobs` (25 per page,
  `offset`, newest first) and `job_details`. The answer is JSON text inside
  `result.content[0].text`.
- Terms (in force from 2026-07-10), §7: commercial bulk extraction needs permission; the
  official interface is described on `/mcp/connect`. No usage limit was found there.
- `job_details` text was exactly 4,000 characters for two of three jobs: it looks cut.
- No posting date. Pay only when the employer states it. The link goes to Dev Radar's page.
- `city` can be empty or a list of countries. Company names can carry extra numbers.
- Search is loose: "support" matched 487 of the 750.

## Approaches

- **A. List all Hungarian jobs each night, get the text of new ones only (recommended).**
  30 requests, about 3 minutes at 5 s apart. Serves every account.
- **B. One search per job name, as on profession.hu.** More requests for nearly the same
  ads, because the search is loose.
- **C. Its alert emails.** Needs an account and a new email reader; content unknown.

The author said yes to A as described in the chat; this document is where to change that.

## Design (A)

- New adapter `sources/devradar.py`: `searched = False`, terms "official public interface",
  not forbidden. On only when `sources.toml` has `[sources.devradar]`.
- **Collect:** pages through `search_jobs` with `country = ["HU"]` until `next_offset` is
  empty, with a hard stop at 60 pages. Refused (403/429): stop for this run, keep the pages
  read. An unexpected answer is a reported problem, never a quiet zero.
- **Ad text:** the adapter is also a `DetailSource`. `fetch_ad(url)` takes the id from the
  link and calls `job_details`. So today's enrich step reads only new, unmerged, unhidden
  jobs, within its existing per-run limit (default 150, newest first).
- **Not `feed_text`:** that field makes a posting the main copy of a duplicate. A cut text
  must not win over a company board's full one. Without it, the copy seen first wins.
- **`PoliteFetcher`** gets a JSON `post()` with the same spacing, retry and user-agent.
- **Card:** place = HU + city + remote/hybrid/onsite; stated pay in the form the card
  parser already reads; skills as tags; no posting date (the app shows first seen).
- **Ranking:** no change. A title that is none of the account's jobs is pushed down as today.
- **No schema change, no prompt change, no change in the Android app.**

## Cost

The notes put an ad read at about $0.00023, so all 750 cost about $0.17 once, then only
new ads. At 150 ads per night shared with profession.hu, the first 750 take at least five
nights.

## Known limits

- The end of a long ad can be missing, so a language or degree rule may not be seen.
- An English title against a Hungarian one stays two cards (known since 8b).

## Tests

Invented answers only, no real ads: paging, the stop rules, refusal midway, odd JSON, empty
city, pay, id from link, text reading, a removed job, merging with a profession.hu copy,
`post()` spacing and retry. Then one real run on a copy of the database before the Asus.

## Before it goes live

No email to Dev Radar: the author's use is personal, and §7 asks permission only for
commercial extraction (decided 2026-12-15). A public or paid version would have to ask.

## Settled while building

- A removed job answers 200 with `{"error": "Nincs ilyen aktív állás."}`: closed.
- Yearly pay in forints is shown as monthly. A cut list of countries in `city` is left out.
- The same job in three towns (ALDI) comes as three jobs, so as three cards.
- Read order: within a night profession.hu's new ads come first, Dev Radar's last, so its
  first 750 only use what is left of the 150.
