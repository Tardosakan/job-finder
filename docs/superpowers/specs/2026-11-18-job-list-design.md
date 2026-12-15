# One job list: My searches is where you say what work you want — Design

Date: 2026-11-18. Status: approved by the author (2026-11-18); built, merged and
deployed on 2026-11-18 (server `6d2b599`, Android `d4d8193`).

**Built differently from this design** (the plan, `docs/superpowers/plans/2026-11-18-job-list.md`,
is what runs): no `PROMPT_VERSION` bump (once `jobs migrate --apply` empties the forms'
job types, the prompt sends no families and its version drops the family hash: one
re-read); no new `job-finder-collect` timer: `job-finder.timer` moved to 01:00 and runs
`collect --night`, whose searches end by 05:30, not 06:30.
Changes the iPhone design's Part 3b (My searches) and the Filters form's Job types.

## Intent and the why

Today a person says what work they want twice: as **job types** in Filters (the AI sorts
every ad into one of them; yours +3, "other" pushed down 8) and as **keywords** in My
searches (what profession.hu is searched for each morning). In the author's mind they are
the same thing, and testers from any field would type the same words twice, or type
keywords that find nothing.

So: **one list of jobs per person, in My searches**, picked from a **researched list of
job titles in Hungarian and English**. Each picked job is searched on profession.hu in
both languages, and it is also what marks an ad as "your job type" (+3), matched against
the list's names without any AI call. Job types leave Filters. Nothing here may add API
spending; it should take some away.

## Goals

1. **A built-in job list** for every field (IT, office, finance, sales, healthcare,
   education, logistics, trades, hospitality, …), about 300–400 everyday titles, each with
   a Hungarian name, an English name and a few close names in either language. Researched
   once from public sources (never by scraping profession.hu), saved in the repo.
2. **My searches picks from the list only:** typing suggests matching entries ("rendsz"
   → "rendszergazda / system administrator"); free text can't be saved. At most **15 jobs
   per person**. No pages setting: every search reads 2 result pages.
3. **A wide search:** each picked job runs its Hungarian name, its English name and its
   close names on profession.hu (each distinct keyword once). A keyword two people's jobs
   share is fetched once.
3a. **Spread over the night:** the collecting starts at 01:00 and spaces its requests so
   it ends by about 06:30 (never closer than today's 5 s); reading and ranking run at
   07:00 as today. The per-run AI reading cap (`max_details`, 150 today) goes to about
   500 (about $0.15 a day at today's prices), inside the planned $10–15 monthly cap.
4. **"My job type" (+3) comes from the list, not the AI:** an ad is one of your jobs when
   its title, or the job title the AI already reads (the `job_type` fact), matches any
   name of one of your jobs. An ad matching none of them is pushed down as "other job
   type" today is. The user never sees these rules (as today).
5. **The AI no longer sorts ads into job types:** the role-family list leaves the ad-reading
   prompt (fewer tokens per ad; `PROMPT_VERSION` bump).
6. **The list grows for free:** a CLI command lists job titles the AI read often in recent
   ads that match no list entry, so the author can add the good ones to the list file.
7. **Filters loses Job types** on the web and in the Android app; the rest of Filters
   stays (Where, My level, Languages, Hide titles).
8. **Android's My searches** gets the same: suggestions from the list, no pages switch.

## Non-goals

- Live suggestions from profession.hu (the web has no internet access, and the site
  forbids scraping).
- Translating ads; changing Where, Level, Languages or Hide titles.
- Automatic additions to the list: a new title always goes in by the author's hand.
- Other job sites' searches (ATS boards stay profile config).

## Anti-goals (a failure even if it works)

- Any new AI call per ad, per keystroke or per search.
- A tester's feed full of ads for jobs they didn't pick because the matching is too loose
  ("munkatárs" alone must never match), or empty because it is too strict (Hungarian
  suffixes: "rendszergazdát", "rendszergazdai" must match "rendszergazda").
- Requests to profession.hu faster than today's spacing, or a night's collecting that
  doesn't finish before the 07:00 reading.
- The author's own feed changing order in a surprising way after the switch.

## Constraints (from `CLAUDE.md` and the code)

- Web rules: Tailscale login per account, JSON POSTs, CSRF, `query_only` GETs; the web
  never imports `pipeline`, `enrich`, `extract.ai`. The list is read from a repo file by
  both web and collector.
- Schema changes are new numbered migrations; only the CLI migrates.
- Changing the extraction prompt: bump `PROMPT_VERSION`, re-read, `local/fact_checks.py`.
- profession.hu: `PoliteFetcher` 5 s spacing, honest `USER_AGENT`, plain job-title
  characters only (the keyword rule from Part 3b stays, and list names follow it).
- Both catalogues (`strings/en.toml`, `hu.toml`) and Android's `values`/`values-hu` for
  every word the screens show; the job names themselves come from the list.
- Today: `saved_searches(profile_id, source, keyword, max_pages, enabled)`;
  `/api/searches` (Part 3b); Filters' job types are `role_families` preferences built by
  `rank/form.py` (`RoleFamilies`, `RoleFamilyOther`); the CV import's AI drafts
  `job_types` (`cv/ai.py`) for the Filters draft.

## Approaches (the author picked C)

- **A. FEOR-08 as the backbone** (~480 official occupations, English via ISCO-08) plus
  everyday names: complete, but the biggest research job, and long suggestions full of
  official names nobody types.
- **B. A hand-researched list of ~300–400 everyday titles by field**, HU + EN + close
  names: matches how ads and people talk; a rare job may be missing at first.
- **C. B, and it grows by itself for free (chosen):** the `job_type` fact the AI already
  writes for every ad shows which titles come in often but aren't listed; a CLI command
  lists them and the author adds the good ones. Starts useful in every field, closes its
  gaps from real ads, no API money.

## Decided by the author (2026-11-18)

- One list in My searches; job types leave Filters.
- Suggestions while typing, only from the researched list, so no useless keywords.
- The list holds Hungarian and English names; both are searched.
- The +3 job-type match uses the list (hidden from the user), not AI money.
- No pages setting: every search reads 2 pages.
- All fields: anyone could be a tester.
- 15 jobs per person; close names are searched too; the collecting is spread over
  01:00–06:30; the reading cap goes to about 500 ads a run.
- Moving today's data: what matches a list entry becomes a picked job, the rest is
  removed. This covers the author's 12 CLI keywords and every account's Filters job types
  and My searches keywords. Nothing stays as a free keyword on an account.

## Claude's calls (correctable)

1. **The list file:** `src/job_finder/data/jobs.toml` (or similar), each entry an `id`
   (stable slug, e.g. `system-administrator`), `field`, `hu`, `en`, `also` (close names,
   either language). The ids, not the names, are what accounts store, so a name can be
   improved later without breaking anyone's choice.
2. **Matching an ad to a job:** case- and accent-insensitive whole words, a name's last
   word may carry a Hungarian suffix (prefix match on that word, minimum 4 letters), every
   word of a multi-word name must appear, in the ad title or the `job_type` fact. Generic
   words alone ("munkatárs", "asszisztens", "specialist") are never a name by themselves.
3. **The night's pacing:** the collector counts the night's requests first (distinct
   keywords × 2 pages), then spaces them evenly across 01:00–06:30, never under 5 s; ad
   pages (`enrich` details) keep their own run at 07:00. If the count doesn't fit, it
   runs at 5 s and logs it. A new timer (`job-finder-collect`, 01:00); the 07:00 run no
   longer collects.
4. **Storage:** an account's picked jobs are stored by list id (a migration);
   `saved_searches` stays only for what the CLI adds (`job-finder search add` keeps
   working for experiments, not shown on the page). The collector turns all picked ids
   into keywords.
5. **Moving today's data:** a one-off CLI step (`job-finder jobs migrate`) prints what
   matched and what was removed, per account, before it changes anything (`--apply`).
5a. **Feed order** (changed 2026-12-15: such an ad that is none of your jobs now gets
   −4, not 0, since the site's loose search brought in e.g. body repairers): an ad found by one of your own searches never gets the "other job
   type" push-down, so the move doesn't sink ads your jobs brought in.
5b. **The prompt bump:** dropping the families from the ad-reading prompt makes open ads
   pending again. It ships before the API credit is topped up, so it merges with the
   re-read already waiting from `extract-v7` (no extra cost); later it is one re-read of
   the open ads (roughly $0.05–0.15).
5c. **Tailored CVs' section sets:** `section_set_for` keys on the list entry's `field`
   instead of the AI's `role_family` (`[section_sets.academic] fields = ["education"]`).
5d. **Android:** the app ships the same day as the server (only the author's phone runs
   it), so the server doesn't keep the old request shapes.
6. **The CV-filled Filters draft:** its AI-drafted `job_types` (already paid for at import)
   are matched to list entries by the same text matching and proposed in My searches
   (picked, up to 5); unmatched ones are dropped. No new AI call.
7. **The growth command:** `job-finder jobs unlisted --days 30` prints the most frequent
   `job_type` facts (with counts) that match no list entry; adding one means editing the
   list file and deploying.
8. **Old rules:** a hand-written preferences file with `role_families` keeps working (the
   code stays), but nothing the screens make uses it any more, so the prompt sends no
   families unless such a file exists.

## Left to the builder

- The exact list contents (researched; about 300–400 entries, all fields, both languages,
  plain job-title characters only), the file format details and a test that every entry
  is well-formed (unique ids, both names, characters the keyword rule allows, no generic
  word alone).
- The suggestion UI on web and Android (a filtered list under the box; tap to add), the
  migration number, API shapes (`/api/searches` changes, `/api/jobs/list` or the list in
  the page), the plan's split into steps.
- Whether the full list is sent to the page (~20–30 KB) or filtered on the server per
  keystroke (a GET with `query_only`).
