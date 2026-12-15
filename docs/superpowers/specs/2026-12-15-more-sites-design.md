# Three more searched sites: design and plan

**Status:** approved in the chat 2026-12-15 ("yes start it"). Order: dreamjob.hu,
cvonline.hu, No Fluff Jobs. This document plans dreamjob.hu in full; each next site gets
its own section here before it is built. Dev Radar has its own, separate design.

## Why

The author sees almost only profession.hu jobs and wants more sites. Alert emails were
turned down: they carry too little of the ad.

## Rules for all three

- All three sites' terms forbid it, like profession.hu's (dreamjob.hu ÁSZF: no scraping or
  bots; cvonline.hu §5.10: protected database; No Fluff Jobs §2.9: no systematic
  downloading). Running them is the author's choice: `forbidden=True`, so each is off
  until `sources.toml` says `enabled = true`.
- Honest `USER_AGENT`, `PoliteFetcher`, night pace. A 403/429 stops that site for the run
  and is reported. No stealth browser, no VPN, no way around a refusal.
- No schema, prompt, web or Android change.

## Approaches

- **A. Search each site by the names of the picked jobs (chosen for dreamjob.hu and
  cvonline.hu).** Reuses My searches and "found by my search"; needs a real search.
- **B. Read the whole list (chosen for No Fluff Jobs, about 350 jobs).** Too many pages on
  the other two (10,953 and 4,804 jobs).
- **C. A real browser.** Not needed: all three answer plain requests.

## dreamjob.hu (checked 2026-12-15)

- Search: `/allasok?q=<words>&oldal=<n>`, 20 cards a page, the total in "Keresési
  eredmények: <strong>N</strong> állás"; no result is a 200 with 0. robots.txt allows it.
- Ad page: schema.org JobPosting, as on profession.hu. A missing ad is a 404.
- Cards state no posting date, only "frissítve" (updated): left empty, the ad page has it.
- Odd data seen: a place that is a page's menu text; pay "365 Ft+/hó".

### Tasks

1. `sources/jobposting.py`: `parse_ad_page()` moves there from `profession_ad.py`, so a
   site's module can be deleted without breaking another's. Behaviour unchanged.
2. `sources/dreamjob.py`: adapter `dreamjob`, `search()` and `fetch_ad()`.
3. `planned_searches(conn, job_sites)`: picked jobs' names for every site that has
   `job_names = True` and is on; profession.hu first, so its copy of a job stays the main one.
4. `pacing.py`: the night's pace covers both hosts.
5. `sources.example.toml`, `docs/architecture.md`, `docs/roadmap.md`.
6. One small real search, then the five checks.

## cvonline.hu (checked 2026-12-15)

- Search: `/hu/allashirdetesek?search=<words>&page=<n>`, pages from 0, 20 cards a page.
  Other parameter names (`query`, `keyword`) are ignored and list everything. No result is
  a 200 with "Jelenleg nincs a keresésnek megfelelő álláshirdetésünk".
- robots.txt: `Crawl-delay: 10`, kept for ad pages too (`PoliteFetcher.at_least()`).
- Cards state title, company, place and date, never pay. Jobs in Austria are among them,
  by name ("Austria", "Bécs, Ausztria"): the place filter drops them.
- Ad page: JobPosting with `jobLocation` and `employmentType` as lists. Missing ad: 404.
- Titles often end with the town ("… - Kecskemét"), so some copies of a job on another
  site are not recognised as the same one.

### Tasks

1. `sources/searched.py`: what dreamjob.hu and cvonline.hu share.
2. `sources/cvonline.py`; Hungarian country names in `places.py`; its host in `pacing.py`.
3. Example config, docs, one small real search, the five checks.
