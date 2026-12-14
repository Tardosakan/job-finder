# Plan: expected salary and earliest start, worked out per job

Asked 2026-12-14 and built the same day, after one-tap apply
(`docs/plan-one-tap-apply.md`). Two answers in the apply kit are now filled in per job
instead of typed once: the expected salary and the earliest start. No AI, no cost.

## Expected salary (Settings: "Suggest per job" or "Always my figure")

`apply_values.salary_ask()`, from this ad's pay and the pay of similar ads:

| This ad states | The ask |
|---|---|
| a range | 80 % of the way up it (what the employer said it pays) |
| only a lowest figure ("from 400 000") | that, or the similar ads' 75th percentile when higher |
| only a highest figure | 95 % of it |
| nothing | the similar ads' 75th percentile, when there are at least 5 |

- **Similar ads:** first seen in the last 180 days, the same role family (when the AI
  gave one, not "other"), else the same job type; no duplicates, never the ad itself.
- **Each ad's figure:** the middle of its range per month (a year ÷ 12, an hour × the
  weekly hours (40 when unknown) × 4.4); figures outside 100 000–10 000 000 Ft a month
  are misreads and left out.
- **Rounded up** to 10 000 Ft, written in the job's language: `750 000 Ft bruttó/hó` /
  `HUF 750,000 gross per month`. A note says where it came from.
- **Too little data**, or "Always my figure": the figure typed in Settings.
- **An ad without pay:** similar ads are the same job of the built-in list; few or close
  ones give 85 % of the KSH average for its FEOR code: `docs/plan-pay-estimate.md`.
- **The net** per month follows in the note, by age (under-25 SZJA rule); a typed
  number is formatted like an ask: `docs/plan-net-salary.md`.
- **Limits:** many Hungarian ads state no pay, so rare roles fall back to the typed
  figure; ads show what's offered, not what people earn.

## Earliest start (Settings: Now, Notice, From a date, My own words)

`apply_values.start_day()` and `start_text()`, worked out each time the kit opens:

- **Now:** the next working day. "Azonnal, 2026. december 15-étől" / "Immediately,
  from 15 December 2026".
- **Notice:** today plus the weeks (0–26), moved off a weekend. "2 hét felmondási
  idővel, 2026. december 28-ától" / "After 2 weeks' notice, from 28 December 2026".
- **From a date:** that day, never before the next working day.
- **My own words:** the text typed in Settings, as before.
- A second answer, **Start date**, has the date alone for forms with a date box:
  `2026.12.15.` / `2026-12-15`.
- The language is the tailored CV's; without one, the ad's (`cv_language()`).
- Hungarian dates take the right suffix (1-jétől, 2-ától, 10-étől, 20-ától).
  Public holidays are not skipped, only weekends.

## Where

- `src/job_finder/apply_values.py` (pure), `db/extractions.pay_facts()`,
  `web/apply.worked_out()` and `similar_pay()`; migration 24 (`profiles.apply_salary_mode`,
  `apply_start_mode`, `apply_start_weeks`, `apply_start_date`).
- The kit's fields carry a `note`; Settings (web and Android) has the two switches.
