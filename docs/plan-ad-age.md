# Ranking tuning: ad-age penalty — Implementation Plan

Date: 2026-10-22 · Spec: `docs/roadmap.md` §8, priority 2 ("Ranking tuning", item 2: the
ad-age penalty). Item 1 (job types) is `docs/plan-ranking-families.md`, deployed 2026-10-22.

**Goal:** old ads sink. #292 (posted 2023-04-21) still scores +5; boards keep some ads
open for years. A per-profile preference pushes an ad down step by step as it ages, with
a reason line that says how old it is. Never punish unfairly: when the age is not known
for sure, the ad counts as younger, not older.

## Decisions

### 1. Which date: the ad's age

Three dates are stored:

| Date | Where it comes from | Trusted? |
|---|---|---|
| `postings.posted_on` from a board | Greenhouse `first_published`, Lever `createdAt`, Workable `published_on`, Teamtailor `pubDate` | Yes |
| `postings.posted_on` from a profession.hu card | "ma", "tegnap" or "Okt 12" with **the year guessed** (`_infer_year()`) | "ma"/"tegnap": yes. A guessed year: **no** |
| `posting_details.posted_on` | the profession.hu ad page's JSON-LD `datePosted` (full year) | Yes |
| `postings.first_seen` | our first sighting | Always there; can only make an ad look younger |

Email alert cards have no date (`posted_on = None`).

Rule (`ad_age()`, the author's piece below):

1. The ad page's date if there is one, otherwise the card's date **unless its year was
   guessed**. A guessed-year date counts as no date.
2. Ignore a date before 2000 (garbage).
3. The age date is the earlier of that date and `first_seen`: if we saw the ad before its
   date says it was posted, it was refreshed or reposted, and our first sighting is the
   honest age. With no trusted date, `first_seen` alone.
4. A date after `today` counts as 0 days.

`first_seen` always exists, so the age is never unknown: the preference always applies.

### 2. Telling a guessed year apart: a flag per posting

The ranker must know, per posting, whether `posted_on` is a guessed-year date. Options:

- **Chosen: a stored flag.** `JobCard.posted_on_guessed: bool = False`; the profession
  adapter sets it, and a new column `postings.posted_on_guessed` keeps it.
- Not chosen: "source is profession" in the ranker. It ties ranking to one adapter's
  name, and "ma"/"tegnap" (exact dates) would be distrusted too.
- Not chosen: re-parsing `posted_text` in the ranker. That moves profession's date
  parsing into `rank/`.

How:

- `sources/posted_dates.py` (new, not an adapter): profession.hu's date parsing moves
  here from `profession.py` (`parse_posted_date()`, `_infer_year()`), plus
  `posted_year_guessed(text) -> bool`: True for the month-day form ("Szeptember 30."),
  False for "Ma" and "Tegnap" (exact) and for text that is no date. It lives outside the
  adapter because the migration needs it too, and nothing outside the registry may
  import an adapter module.
- `profession.py`: `_parse_card()` sets `posted_on_guessed = posted_on is not None and
  posted_year_guessed(posted_text)`.
- Board adapters and `profession_alert.py` leave the default (False; alerts have no date).
- `db/migrations/0007_posted_guessed.sql` adds the column and **backfills existing rows
  from the stored card text**: `postings.posted_text` is stored, so each profession.hu
  row is checked again with `posted_year_guessed()` itself (`migrate()` registers it as
  an SQL function, so the rule lives in one place):
  ```sql
  ALTER TABLE postings ADD COLUMN posted_on_guessed INTEGER NOT NULL DEFAULT 0
      CHECK (posted_on_guessed IN (0, 1));
  UPDATE postings SET posted_on_guessed = 1
   WHERE source = 'profession' AND posted_on IS NOT NULL
     AND (posted_text IS NULL OR posted_year_guessed(posted_text));
  ```
  A profession.hu date without its text can't be checked: the safe default is to
  distrust it (flag 1, so `first_seen` is used). Board rows keep 0: their dates are
  their own.
- `migrate(conn, target=6)` stops at a given version, so a test can build a schema-6
  database, add rows, then migrate.
- `db/postings.py`: the upsert writes `posted_on_guessed` together with `posted_on` (a
  scraped card updates both each run; an alert card fills only empty columns and has no
  date, so it never touches them).

**Schema version: 7.**

### 3. The preference: steps, per profile

```toml
[[preference]]
label = "old ad"
group = "other"
action = "push_down"
weight = 3
older_than_days = [30, 90, 365]
```

- A new match kind, `AdAge(steps)`, stored in the preference JSON like `RoleFamilies`,
  so it is per profile and `prefs_fingerprint()` covers it unchanged.
- Points = weight × steps passed (like `per_term`). "Older than" is strict: day 30 is
  free.

| Age | Points (weight 3) |
|---|---|
| 0–30 days | 0 |
| 31–90 days | −3 |
| 91–365 days | −6 |
| over a year | −9 |

#292 (+5, posted 2023-04-21, a board date) → −4.

- `action = "hide"` with one step is a hard cut-off (`older_than_days = [730]`). Start
  with push-down, as with job types; switch if `swipes --mismatches` never shows a liked
  old ad.
- Validation (`prefs.py`): steps non-empty, whole numbers > 0, unique, ascending;
  `boost` and `negate` rejected.
- Evergreen "always hiring" ads get no exemption for now (see Later).

### 4. Reason lines

| Case | Reason line |
|---|---|
| Trusted date | `-6 old ad: 4 months (posted 2026-06-10)` |
| `first_seen` (no trusted date, or seen earlier) | `-3 old ad: 45 days (seen since 2026-09-07)` |
| Very old | `-9 old ad: 3 years (posted 2023-04-21)` |

Age wording: days below 60, months below two years, then years.

### 5. The score now changes with time: pass `today`

This is the first ranking input that changes without new data. `job_view()` takes
`today` and `page_posted_on` (the ad page's date) as keywords instead of reading the
clock; the feed passes `now.date()` and `detail_posted_on`, `show` its own clock.
Without `today` (the card checks in `enrich`) an age rule is unknown and adds nothing.
The age is worked out only when an age rule is evaluated.

**Mismatch report:** `current_rankings()` ranks swiped jobs as of today, so a job liked
when fresh would later look like a mismatch. `current_rankings(conn, as_of, prefs)` now
takes `{posting_id: day}`, and `swipes --mismatches` passes each swipe's day
(`decisions.decided_at`).

## Files

- `src/job_finder/sources/posted_dates.py` (new): the date parsing moved out of
  `profession.py`, plus `posted_year_guessed()`
- `src/job_finder/sources/base.py`: `JobCard.posted_on_guessed`
- `src/job_finder/sources/profession.py`: sets the flag in `_parse_card()`
- `src/job_finder/db/migrations/0007_posted_guessed.sql`
- `src/job_finder/db/migrate.py`: registers `posted_year_guessed`; `target=`
- `src/job_finder/db/postings.py`: upsert column; `active_postings()` and
  `postings_with_ad()` also select `detail_posted_on`
- `src/job_finder/rank/prefs.py`: `AdAge`, `older_than_days`, validation, JSON round trip
- `src/job_finder/rank/ranker.py`: the date fields on `JobView`, `job_view(...,
  today=, page_posted_on=)`, `ad_age()` (the author's), `_age()`, `_steps_passed()`,
  `_age_words()`, an `_evaluate()` branch, the step count in `_reason()`
- `src/job_finder/rank/feed.py`: `today`; `current_rankings()` with `as_of`
- `src/job_finder/cli.py`: `show` passes today and the page date; `swipes --mismatches`
  passes the swipe days
- `src/job_finder/examples/it_support_preferences.toml`: the entry + header line
- `docs/roadmap.md`, `CLAUDE.md`

No prompt change, no re-read, no AI cost.

## Tests (first)

- `test_posted_dates.py`: "Szeptember 30." → guessed; "Ma", "Tegnap", no date → not.
- `test_profession_parser.py`: a "Szeptember 30." card is flagged, a "Tegnap" card isn't.
- `test_db.py`:
  - schema pin 7;
  - **migration 7 backfill**: a schema-6 DB with profession rows "Szeptember 30.",
    "Ma 08:15", "Tegnap 02:19", a date without its text, a text without a date, and a
    Greenhouse row with a date → flags 1, 0, 0, 1, 0, 0;
  - the upsert stores and refreshes the flag; an alert card leaves it alone.
- `test_ranker.py`, `ad_age()`:
  - board date only → that date;
  - ad-page date and a card date → the ad-page date;
  - **a guessed-year card date only → `first_seen`, even when the guessed date is
    earlier** (the unfair case: "Okt 23" guessed as last year);
  - a guessed-year card date and an ad-page date → the ad-page date;
  - a trusted date later than `first_seen` → `first_seen`; equal → "posted";
  - a date before 2000 → ignored; no date → `first_seen`; `first_seen` after today → 0.
- `test_ranker.py`, scoring: 30 / 31 / 91 / 400 days → 0 / −3 / −6 / −9; the reason
  texts ("posted" vs "seen since", days / months / years); a guessed date gives no
  reason; the hide variant; the page date through `job_view()`; no `today` → no reason.
- `test_prefs.py`: parse, hide with one step, JSON round trip; empty, unsorted,
  duplicate, zero, negative, non-integer steps rejected; `boost` and `negate` rejected.
- `test_feed.py`: the view carries the dates from the query; the feed ranks as of
  `now`; `current_rankings()` ranks as of the given day.
- `test_fingerprint.py`: a steps edit changes the fingerprint.

## Your piece: `ad_age()` in `ranker.py`

```python
def ad_age(
    card_posted: date | None,
    card_guessed: bool,
    page_posted: date | None,
    first_seen: date,
    today: date,
) -> tuple[int, str]:
    """(age in days, the reason's basis: "posted 2023-04-21" or "seen since ...")."""
```

About 8–10 lines, each a choice from §1: which date wins, the guessed-year card date,
a future or pre-2000 date, and which basis the reason line names.

## Deploy on the Asus

Outside 06:25–07:40 (the backup and collect timers). A migration (schema 7, applied by
the first CLI command), no unit file changes, no new dependency, no AI cost. Note the
Asus's commit before pulling: it is the rollback target.

1. **Stop, back up, pull, check:**
   ```
   $ cd /srv/job-finder
   $ git rev-parse --short HEAD                                  # write it down
   $ sudo systemctl stop job-finder.timer job-finder-backup.timer job-finder-web
   $ uv run --frozen job-finder backup --dir /srv/job-finder-backups
   $ git pull && uv sync --frozen && uv run --frozen pytest -q | tail -1
   ```
2. **Preferences** (an import replaces all of them, so the file keeps every other rule;
   the import is the first CLI command on the new code, so it migrates to schema 7):
   ```
   $ nano my-preferences.toml                                     # add the "old ad" block
   $ uv run --frozen job-finder prefs import my-preferences.toml
   $ uv run --frozen job-finder prefs list | grep "old ad"
   ```
3. **Schema 7 and the backfill:** prints `7`, then the flags per source (profession
   rows "Szeptember 30." style get 1, boards 0):
   ```
   $ uv run --frozen python -c "import sqlite3; c = sqlite3.connect('file:/srv/job-finder/data/job-finder.db?mode=ro', uri=True); print(c.execute('PRAGMA user_version').fetchone()[0]); print(c.execute('SELECT source, posted_on_guessed, count(*) FROM postings WHERE posted_on IS NOT NULL GROUP BY 1, 2').fetchall())"
   ```
4. **Check #292 and the feed:**
   ```
   $ uv run --frozen job-finder show 292 | tail -12                # -9 old ad: 3 years (posted 2023-04-21)
   $ uv run --frozen job-finder ranked | head -40
   ```
5. **Start again:**
   ```
   $ sudo systemctl start job-finder.timer job-finder-backup.timer job-finder-web
   ```
6. **Phone:** old ads lower, with `-N old ad: …` among the reasons.

**Rollback** (the old code refuses schema 7 and can't parse `older_than_days`, so the
backup from step 1 goes back):
```
$ sudo systemctl stop job-finder.timer job-finder-backup.timer job-finder-web
$ cd /srv/job-finder/data && mv job-finder.db job-finder.db.broken && rm -f job-finder.db-wal job-finder.db-shm
$ cp /srv/job-finder-backups/job-finder-YYYY-MM-DD.db job-finder.db && chmod 600 job-finder.db
$ cd /srv/job-finder && git checkout <the commit from step 1> && uv sync --frozen
$ nano my-preferences.toml                                     # take the "old ad" block out
$ sudo systemctl start job-finder.timer job-finder-backup.timer job-finder-web
```

## Later

- Evergreen ads: an `unless` keyword list ("folyamatos", "always hiring") if the
  mismatch report shows liked old ads.
- Duplicate groups: use the earliest `first_seen` of the whole group, not just the
  canonical posting's.
- Show the age on the card front (design pass).
