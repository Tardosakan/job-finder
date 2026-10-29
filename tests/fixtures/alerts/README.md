# Alert email fixtures

Anonymised profession.hu job-alert emails (received 2026-10-17 and 2026-10-19). The
markup is the real one, cut down to a few jobs; every job's title, company, place, salary,
link and id (`31000xx`) is invented, and every tracking token, account id, address and
name is replaced (`TOKEN`, `0`, `alerts@example.com`, `Kedves Teszt!`). The tracking pixel
and the Outlook-only button copies are removed. Headers are written by hand, including an
invented `Authentication-Results` line.

- `search_alert.eml`: a saved-search alert: 4 matches (an hourly wage; a promoted ad with
  an id-only link, applicants and their expected pay but no salary; `Hibrid •` with a
  salary range; a monthly salary), then 2 "Neked ajánlott" jobs with title and company only.
- `applied.eml`: an application confirmation ("Jelentkezés sikeresen elküldve …",
  received 2026-10-16) from `noreply@profession.hu`: the title and company rows only, the
  "Hasonló állások" block, salary, CV file name and the attached PDF removed; the job and
  the addressee (`Teszt Elek <teszt@example.com>`) are invented.
- `top5.eml`: a "TOP 5 állás neked válogatva" email with 3 jobs (no salary; promoted with
  salary, applicants and expected pay; `Hibrid •` with a slug holding other numbers).

`tests/test_alert_fixtures.py` checks for the personal-data patterns. Real emails stay in
the git-ignored `local/alerts/`.
