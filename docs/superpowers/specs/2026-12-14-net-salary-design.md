# Net salary next to the expected salary — design (short)

Approved 2026-12-14. Follows `docs/plan-apply-values.md`.

## Intent

On the Apply screen, the Expected salary answer is gross ("800 000 Ft bruttó/hó"). The
author wants to see, for every job, what that leaves in hand each month, worked out for
their own age, as a round number.

## What changes

- **The value** (what Copy copies) stays gross: Hungarian forms ask for gross. The figure
  typed in Settings is now formatted like a worked-out ask ("800000" →
  `800 000 Ft bruttó/hó` / `HUF 800,000 gross per month`) when it is a plain number;
  other text ("megegyezés szerint") stays as typed and gets no net.
- **The note** under it adds the net, after the existing note when there is one:
  `≈ 640 000 Ft nettó/hó` / `≈ HUF 640,000 net per month`.
- **The math** (Hungarian rules, employee side):
  - TB járulék 18.5 % of gross, at every age.
  - SZJA 15 % of gross; under 25 only on the part above that year's limit
    (2026: 715 765 Ft a month, the previous July's average gross wage).
  - Under 25 lasts to the end of the month of the 25th birthday.
  - Example: 800 000 gross, under 25 → 800 000 − 148 000 − 12 635 = 639 365 → 640 000.
- **Age** from the approved master CV's `contact.birth_date`, against the month the kit
  is opened. No birth date → the standard rule (66.5 %).
- **Rounding:** to the nearest 10 000 Ft.
- **Limits per year:** a small table in code; a year without an entry uses the latest
  known one. A new year is a one-line change.
- **Server only:** the kit field's `note` already shows on the web and in the Android app.

## Approaches

- **Age-aware, birth date from the CV** (picked by the author): correct for the author now
  and switches by itself after the 25th birthday.
- Standard rule only (66.5 %): simpler, but about 120 000 Ft too low for the author today.
- A net figure typed by hand in Settings: no math, but it doesn't follow each job's ask.

## Non-goals

Family, first-marriage, under-30 mothers' and other allowances; part-year or hourly
pay details beyond the monthly figure the ask already is; showing net anywhere else
(Feed, detail).

## Left to the builder

Where exactly the birth date reaches `web/apply.worked_out()`; the pure function's name
and home (`apply_values.py` fits); the note's join character.
