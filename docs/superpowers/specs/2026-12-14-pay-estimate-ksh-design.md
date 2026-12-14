# Expected salary for ads without pay: the job list, KSH, found ads — design

Approved 2026-12-14. Builds on `docs/plan-apply-values.md` and `docs/plan-net-salary.md`.

## Intent and why

The apply kit's Expected salary is worked out per job (`apply_values.salary_ask()`). For an
ad that states no pay it needs 5 "similar" found ads with pay. On the live server every
ad's `role_family` is `None`, so "similar" falls back to the exact same `job_type` text,
almost never 5 (155 of 1 735 ads in 180 days state pay, over many titles). The kit shows
the figure typed in Settings (800 000) for nearly every job.

The author wants a real estimate for jobs whose ad states no pay, from a public baseline
(KSH) that the app corrects with the market it actually sees.

## The idea

"Similar" means **the same job of the built-in job list** (`data/jobs.toml`, the list
My searches picks from), found from the ad's title or the AI's job title with
`jobs.py`'s matching: no AI call, no re-read, works for every ad already in the database
(the saved jobs too). Each list job may carry a **FEOR'08 code**; KSH publishes the
average monthly gross per FEOR code.

## Goals

For an ad that states **no pay**, the ask is:

1. **Found ads**: when 5+ found ads with pay (180 days, no duplicates, never the ad
   itself, as now) are the same list job, and their 75th percentile is more than **15 %**
   below or above the KSH figure of step 2, the ask is that 75th percentile (rounded up
   to 10 000, as now). With 5+ such ads and no KSH figure: that 75th percentile too.
2. **KSH**: otherwise, **85 %** of the KSH average for the list job's FEOR code (the
   entry-level share), rounded up to 10 000.
3. **As today**: no list job → the `role_family` / same-`job_type` similar ads as now;
   then the figure typed in Settings.

An ad that states pay: unchanged. The note names the source, e.g. "85 % of the KSH
average for rendszergazda (2025)" or "Above most of 7 similar ads (top quarter)"; the net
(`docs/plan-net-salary.md`) follows.

## Non-goals

Role families for pay (the earlier idea: dropped); re-reading ads; an AI pay guess;
scraping salary sites; KSH by region or experience; a UI for the KSH table or codes.

## Anti-goals

- An estimate shown as the ad's own pay: the note always names the source.
- An IT-only app: codes live in the job list's data (every field), KSH figures in a data
  file keyed by code; nothing in code names an occupation (`CLAUDE.md`).

## Constraints

- KSH: STADAT table 20.1.1.52 (average monthly gross earnings of full-time employees by
  FEOR'08 occupation, employers of 5+), open public data typed into
  `src/job_finder/data/` by hand with its year and source; never fetched at run time.
  Seen for 2025 (to check against the table): 3141 IT and communication systems
  technician 895 645 Ft; 3143 computer network and systems technician 921 073 Ft;
  2142 software developer 1 364 606 Ft. A new year: one edit of the data file.
- FEOR codes go on the list jobs the builder can map with confidence (at least the
  author's picked jobs and the IT section); a job without a code skips step 2.
- `web` stays web-safe; `jobs.py` and the data files are plain data (already web-safe).
- No migration needed (no stored data changes).

## Decided by the author

85 % of KSH for entry level; 15 % as "much lower or higher"; 5 ads minimum; the job list
instead of role families.

## Calls (mine)

- The 15 % test compares the found ads with the KSH figure the app would use (85 %).
- An ad matching several list jobs: the first match among the viewing account's picked
  jobs (My searches order), else the first in the list's order.
- KSH figures as published (monthly gross, no uplift for the data year).
- An ad with only a lowest or highest figure: unchanged (`salary_ask()` as now).

## Left to the builder

The exact FEOR codes (listed in the plan for the author's check), the data file format,
the note's copy in both languages, and how `pay_facts()` brings the title for matching.
