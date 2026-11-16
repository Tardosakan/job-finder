# Show pay as hour / week / month / year, and a Settings screen

Status: design, agreed 2026-11-15 in conversation. Grows small open item 8 (`docs/roadmap.md`
§8, "Small open items": the `weekly_hours` fact) into a per-profile pay setting.

## Why

Pay in ads comes in different periods: "2 200 Ft/óra", "600 000 Ft/hó", sometimes yearly.
Today the card shows the ad's own period, plus a monthly estimate for full-time hourly jobs
only (`docs/plan-restyle.md`, R4, "Salary, hourly jobs"). Part-time hourly jobs get no
estimate, because the weekly hours aren't read. The author wants to compare jobs at a
glance in **one period they choose**: every card shows pay in that period, worked out
where the ad gives another one.

## Goals

1. A `weekly_hours` fact read from the ad (item 8), so part-time pay can be converted.
2. A per-profile setting **"Show pay as": Hour | Week | Month | Year**, default Month.
3. Every salary on the Feed (cards, List rows, the detail view), web and phone, shows in
   the chosen period. A worked-out figure starts with "≈", and the ad's own figure goes on
   the small line below it.
4. On the phone, a **Settings** screen on Me that holds the two notification switches
   (moved from today's Notifications screen) and the pay choice.
5. Switching feels smooth (see "Smooth switching").

## Non-goals

- No new notifications (roadmap §8 item 10 stays on hold).
- No change to ranking or to List's salary sort. The sort keeps comparing monthly gross
  (`comparable_salary()`), so the order is the same whatever period is shown. (It does
  start using the new hours helper, §2, so part-time hourly jobs with known hours get
  sorted instead of going last. List's salary box stays monthly.)
- No net↔gross conversion on the card. The basis (gross / net / unknown) stays as the ad
  says. Only the period changes.
- Daily pay ("napi") and ads with no period keep showing as they do today, unconverted.

## Anti-goals

- **A figure that pretends to be the ad's.** Any converted number carries "≈", and the
  ad's figure stays visible under it.
- **A guess where we don't know the hours.** Without the hours (part time with no
  `weekly_hours`; an ad that doesn't say part time counts 40, §2), an hourly figure is
  never turned into week/month/year, and a weekly/monthly/yearly figure is never turned into
  hourly. The card shows the ad's own figure, unconverted, with no "≈".
- **Web and phone disagreeing** about the choice.

## Approaches considered

- **A. The server converts (picked).** The choice is stored per profile in the DB. The
  server builds the salary text in that period and sends it ready to show, to the web
  templates and through the API (`salary`, `salary_lines` in `web/api.py` already carry
  server-made text, so the phone's cards need no change). One place for the maths
  (`web/display.py`), and web and phone always agree. Cost: a migration and a GET for the
  phone.
- **B. The server sends all four, the client picks.** No migration, but web (cookie) and
  phone (DataStore) can disagree, and the API carries four times the salary text. Rejected:
  the author wants them to agree.

## What was decided

### 1. The `weekly_hours` fact (prompt change)

- New optional field on `Facts` (`extract/facts.py`): `weekly_hours: int | None`, default
  `None`, so facts read before it still load.
- What the model writes:
  - weekly hours as stated ("heti 30 óra" → 30);
  - daily hours × 5 ("napi 4 óra" → 20; "napi 6 órás" → 30);
  - a range → **the lower end** ("heti 20–30 óra" → 20), so the estimate never promises
    too much;
  - flexible or not stated ("rugalmas", nothing) → `null`.
- Bump `PROMPT_VERSION` to `extract-v6`, re-read (`job-finder enrich --limit 200`), run
  `local/fact_checks.py`, and add a check for at least: a weekly figure, a daily figure, a
  range, and a flexible one (CLAUDE.md, "Rules").

### 2. Hours per week a job counts

One helper decides the hours, from the employment items and the facts:

- `weekly_hours` known → that number (also for a full-time ad that states e.g. 36 hours);
- else the ad says part time ("Részmunkaidő") → unknown (no hour↔other conversion);
- else → 40. *Changed 2026-11-16 (the author, after trying Hour on the phone): it was
  "full-time only → 40, else unknown", which left Hour a mix of hourly and monthly
  figures, because ATS boards give no employment items.*

Hours per month = weekly × 4.4 (so 40 h/week = 176, today's `HOURS_PER_MONTH`).

### 3. The conversion

Work in monthly as the middle step:

| from \ to | hour | week | month | year |
|---|---|---|---|---|
| hour | as is | × weekly hours | × weekly × 4.4 | × weekly × 4.4 × 12 |
| week | ÷ weekly hours | as is | × 4.4 | × 4.4 × 12 |
| month | ÷ (weekly × 4.4) | ÷ 4.4 | as is | × 12 |
| year | ÷ (weekly × 4.4 × 12) | ÷ 12 ÷ 4.4 | ÷ 12 | as is |

- Only the conversions to or from **hour** need the hours. Week, month and year convert
  among themselves always.
- Both ends of a range convert; an open range ("from 400 000") stays open.
- Rounding: hourly to the nearest 10 Ft; weekly, monthly, yearly to the nearest 1 000 Ft;
  halves up (as `_per_month()` does today).
- The same rules apply to the card's own text (`parse_card_salary()`) and to the AI's
  numbers (`salary_period`), in today's order: card text first.

### 4. How it looks (preview agreed, 2026-11-15)

Card foot, chosen Month, ad says 2 200 Ft/hr gross, part time 20 h/week:

```
≈ 194 000 Ft · Gross/mo
2 200 Ft/hr gross in the ad
```

Same ad, chosen Hour (no conversion, so no "≈" and no second line):

```
2 200 Ft · Gross/hr
```

- The main line: "≈ " when converted, the figure, "Ft", then "· Gross/<period>"
  (or Net/…, or "Per <period>" when the basis is unknown, as the hourly line does today).
- The second line: the ad's own figure in its own period, only when converted.
- This replaces today's hourly line with the monthly estimate at its end
  (`salary.month_estimate`, `SalaryView.estimate`): with the new rule a monthly choice
  shows the estimate as the main figure instead.
- List rows' short figure (`SalaryView.short`) uses the chosen period too, with "≈" when
  converted.
- The card's hours fact tag shows the weekly hours when known: "Part time · 20 h/wk".
- Strings in `web/strings/en.toml` (none in code or templates): per-period basis keys for
  each of gross / net / unknown, the "≈" format, and the "in the ad" line.

### 5. Storage and API

- Migration `0017`: `ALTER TABLE profiles ADD COLUMN pay_period TEXT NOT NULL DEFAULT
  'month'`, with a CHECK on `hour | week | month | year`. Per profile, next to
  `cv_after_like`; helpers `pay_period()` / `set_pay_period()` in `db/accounts.py`.
- `POST /api/settings`: both fields become optional (a missing one is unchanged); the reply
  gives both. The web's existing `cv_after_like` call keeps working.
- New `GET /api/settings` → `{cv_after_like, pay_period}`, for the phone.
- The feed, the detail and List read the profile's `pay_period` and pass it into
  `salary_view()`.

### 6. Web

The web has no notifications, so no separate Settings page. Me gets a **Pay** card like
Appearance: "Show pay as", the four-part `jf-switch`, and the one-line note under it. It
posts to `/api/settings`.

### 7. Phone (Android repo)

- Me: the bell item becomes a **Settings** row ("Notifications, pay", the `jf-items` row
  style) leading to the new screen.
- Settings screen: section **Notifications** with the two switches as today (still kept in
  DataStore on the phone), then section **Pay** with a card "Show pay as", the
  Hour | Week | Month | Year segmented switch and the note: "Pay given another way is
  worked out and marked ≈. Full time counts 40 hours a week; part time the ad's hours."
- `NotificationsScreen.kt` goes away; its switches move into the Settings screen.
- The cards need no change: they show the server's salary text.

### Smooth switching

- Tapping a choice highlights it at once; the POST runs in the background. If it fails,
  the switch goes back to the old choice with a short "Not saved" message.
- After a successful change, the phone's Feed (kept alive in `AppNav.kt`) refreshes
  quietly: the cards stay on screen and only the salary text updates, no spinner, no
  empty screen. The order doesn't change.
- On the web, going back to the Feed loads it fresh anyway.
- The ~1 s it takes the server to rank a feed may show the old figures for a moment. A fade
  on the salary line is a later polish, not part of this.

## Left to the builder

- Function names and how `salary_view()` takes the period (a parameter is the obvious way).
- The exact string keys and their English wording, within the rules above.
- The order of the work. Suggested: the fact (and its re-read) first, then the server
  (migration, conversion, API, web), then the phone.
- Tests: the conversion table with each "can't convert" case, the rounding, the default
  for old profiles, the API's optional fields, and the old-facts-still-load case.
