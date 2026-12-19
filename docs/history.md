# History

What was built, deployed and decided, newest first. Moved out of `CLAUDE.md` on 2026-10-23
so that file stays short; the current status lives there, everything before it lands here.
Dates come from the commits. The live deployment is on the Asus (`docs/plan-deploy-asus.md`).

## 2026-12-17 — Where we are (2026-12-17, search on Saved › Applied)

- **Live:** server `724c763` on the Asus since 2026-12-17 19:44 (schema 26; tests 3127 on
  this PC and CI, not run on the Asus). App `afe74e9` on the phone (release), checked there.
  Both repos pushed. `.env`: AI cap $10, `JOB_FINDER_TRANSLATE=subscription`,
  `JOB_FINDER_MAX_DETAILS=1000`.
- **Rollback to `0cc9fc6`** (web and worker stopped): `DROP TABLE posting_briefs; PRAGMA
  user_version = 25;`, or restore
  `/srv/job-finder-backups/before-saved-search-2026-12-17.db`. Further back than `0cc9fc6`:
  also the `english` step in `docs/history.md` (2026-12-16).
- **Built today** (`docs/plan-saved-search.md`): search by job or company on Saved ›
  Applied; a tap opens the job's page for a phone call, with "In short" (what the company
  does, what the job is), written from the ad only, by the worker, free on the
  subscription. All 63 applied jobs have theirs; new ones get it after I mark them applied.
- **Night run of 12-17 (#73) was fine:** 01:02–05:30, 1,155 new (Himalayas 533,
  profession.hu 327, Jobicy 148, cvonline.hu 87, Dev Radar 34, dreamjob.hu 24, boards 2).
  The 1,000 limit was used up, about $0.21; all 1,000 translated; 1 ad failed (no
  description). 286 Dev Radar ads read; 155 that pass the filters were still unread.
- **What the picks and sites bring** (new / visible / scored 5+): Linux engineer best
  (62/25/8); SAP consultant mostly junk (156/21/1), I may remove it in My searches;
  Himalayas useful (533/162/14), Jobicy weak (148/39/1).
- **Data check:** 4,716 live ads, 52% from profession.hu; 375 of the 2,785 read ads (13%) have
  a salary. 263 more mention money but have no stored salary.
- **First: check the night run of 12-18** (`uv run --frozen job-finder runs --limit 3` on
  the Asus): were the 155 waiting Dev Radar ads read?
- **Then plan:** a nightly search of profession.hu's IT category (4 of 20 wanted jobs were
  never collected: their names aren't searched). No code before the plan.
- **Offered, not decided:** read 20 of those 263 ads, to see if the salary reading misses some.
- **Small, open:** "beszerzési tanácsadó" and "software implementation specialist" for
  `jobs.toml`; "Middle" in a title doesn't count as medior. Maybe: the AI records "student
  status required" apart from internships (a prompt change).
- **Turned on 2026-12-16:** Himalayas and Jobicy (remote jobs, official APIs; Jobicy is
  mostly senior), only in the Asus `sources.toml`. They share the 1,000 ads. Off
  again: `enabled = false` (copy without them: `sources.toml.before-remote`). Rollback to
  code older than a site: also take its `[sources.…]` block out of `sources.toml`. dreamjob.hu and cvonline.hu are forbidden by
  their terms, on by my choice.
- **Known:** a town in the title ("… - Kecskemét", cvonline.hu) or a job in three towns
  (ALDI, Dev Radar) shows as several cards. Dev Radar cuts long ads at 4,000 characters.
- **Next sites:** No Fluff Jobs (IT, ~350; how to read past 100 is unsolved); workly.hu and
  Zyntern (juniors; terms and size not checked). Not LinkedIn/Indeed; no alert emails.
- **Mine, in the app:** Filters hidden words `lakatos`, `hegesztő`.
- **Left as it is by choice:** the degree rule (MATE without an end year counts as a degree).
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342.
- **Not yet checked on the phone:** a CV approved by itself; the tidier Settings.
- **This PC's API key is rejected (401):** paid AI commands work only on the Asus.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; the master CV says
  "Microsoft 365 (World…": Word; profession.hu salary (nettó ~600 000); a profile photo.
  Results in the master CV.
- **Graph current:** `/graphify . --update` at `724c763` plus this note;
  top bridge still `create_app()` (see "Some day"). In an update, read **all** the
  code files again (free), not only the changed ones: else their links to the rest go.
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

## 2026-12-16 — Where we are (2026-12-16, ads in English)

- **Live:** server `0cc9fc6` on the Asus since 2026-12-16 16:04 (schema 25, no migration;
  tests 3103 on the Asus). Both repos pushed; app `1de4234` (tidier Settings) is for the
  phone as release. `.env`: AI cap $10, `JOB_FINDER_TRANSLATE=subscription`.
- **Rollback to `5378546` needs a step first:** old code refuses facts with `english`:
  `UPDATE extractions SET facts = json_remove(facts, '$.english')`, or restore
  `/srv/job-finder-backups/before-english-2026-12-16.db`.
- **Built today:** English mode shows the ads in English (title, tasks, skills,
  qualifications; display only, rules and CVs use the ad's own words). New ads: the switch
  is `subscription` (free, after the reading; a failure is a Discord warning and waits for
  the next night) or `api` (about 3 cents per 500 ads). All open ads read before are done.
  Also: no Hungarian left in English mode's own texts, Settings the same on web and app.
- **Student jobs** (Filters, earlier today): hidden by the AI's `student_job` and by my
  word list, internships too, by choice: I can't apply.
- **First night of the new sites (run 72) was fine:** 1,663 new (Dev Radar 746, cvonline.hu
  453, dreamjob.hu 340, profession.hu 123), no parse errors, done 05:12. The limit was 500
  ads a night and it was used up: Dev Radar is read last, so 0 of its 695 were read.
  Unread ads wait 14 days. **The limit is 1,000 from the 12-17 run**
  (`JOB_FINDER_MAX_DETAILS=1000` in the Asus `.env`; without that line: 500).
- **My searches changed:** out műszerész, accountant, operations manager, compliance; in
  Linux engineer, network engineer and a few more I added (not listed yet).
- **First: check the night run of 12-17** (`uv run --frozen job-finder runs --limit 3` on
  the Asus): far fewer new than 1,663? Dev Radar ads read? What did the newly picked jobs
  bring, and which bring only junk? Himalayas and Jobicy: errors, how many, any use?
  First night of the free translation: any `not_translated` warning, new ads in English?
- **Then plan:** a nightly search of profession.hu's IT category (4 of 20 wanted jobs were
  never collected: their names aren't searched). No code before the plan.
- **Small, open:** "beszerzési tanácsadó" and "software implementation specialist" for
  `jobs.toml`; "Middle" in a title doesn't count as medior. Maybe: the AI records "student
  status required" apart from internships (a prompt change).
- **Turned on 2026-12-16:** Himalayas and Jobicy (remote jobs, official APIs; Jobicy is
  mostly senior), only in the Asus `sources.toml`, no deploy; first run 12-17 01:00. They
  share the 1,000 ads. Off again: `enabled = false` (copy without them:
  `sources.toml.before-remote`). Rollback to code older than a site: also take its
  `[sources.…]` block out of `sources.toml`. dreamjob.hu and cvonline.hu are forbidden by
  their terms, on by my choice.
- **Known:** a town in the title ("… - Kecskemét", cvonline.hu) or a job in three towns
  (ALDI, Dev Radar) shows as several cards. Dev Radar cuts long ads at 4,000 characters.
- **Next sites:** No Fluff Jobs (IT, ~350; how to read past 100 is unsolved); workly.hu and
  Zyntern (juniors; terms and size not checked). Not LinkedIn/Indeed; no alert emails.
- **Mine, in the app:** Filters hidden words `lakatos`, `hegesztő`.
- **Left as it is by choice:** the degree rule (MATE without an end year counts as a degree).
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342.
- **Not yet checked on the phone:** a CV approved by itself; the tidier Settings.
- **This PC's API key is rejected (401):** paid AI commands work only on the Asus.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; the master CV says
  "Microsoft 365 (World…": Word; profession.hu salary (nettó ~600 000); a profile photo.
  Results in the master CV.
- **Graph current:** `/graphify . --update` at `0cc9fc6` plus this note;
  top bridge still `create_app()` (see "Some day"). In an update, read **all** the
  code files again (free), not only the changed ones: else their links to the rest go.
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

## 2026-12-16 — Where we are (2026-12-16 night, Himalayas and Jobicy on)

- **Live:** server `fb39250` on the Asus since 2026-12-16 (schema 25, no migration; tests
  2995 on the Asus; rollback `9c861ac`, then the app back to `270b289` too). App `60e9a88`
  on the phone (release): its Filters need the new server. Both repos pushed. `.env`: AI
  cap $10.
- **Built today:** Filters → Student jobs (web and app): hides by the AI's `student_job`
  and by a word list the person edits (title or company); off by default, on for me: 119
  hidden, none the AI read as student work left in the Feed. Internships go too, by choice:
  I can't apply.
- **First night of the new sites (run 72) was fine:** 1,663 new (Dev Radar 746, cvonline.hu
  453, dreamjob.hu 340, profession.hu 123), no parse errors, done 05:12. The limit is **500
  ads a night** (`JOB_FINDER_MAX_DETAILS`, not 150) and it was used up: Dev Radar is read
  last, so 0 of its 695 were read. Unread ads wait 14 days; the limit stays 500.
- **My searches changed:** out műszerész, accountant, operations manager, compliance; in
  Linux engineer, network engineer and a few more I added (not listed yet).
- **First: check the night run of 12-17** (`uv run --frozen job-finder runs --limit 3` on
  the Asus): far fewer new than 1,663? Dev Radar ads read? What did the newly picked jobs
  bring, and which bring only junk? Himalayas and Jobicy: errors, how many, any use?
- **Then plan:** a nightly search of profession.hu's IT category (4 of 20 wanted jobs were
  never collected: their names aren't searched). No code before the plan.
- **Small, open:** "beszerzési tanácsadó" and "software implementation specialist" for
  `jobs.toml`; "Middle" in a title doesn't count as medior. Maybe: the AI records "student
  status required" apart from internships (a prompt change).
- **Turned on 2026-12-16:** Himalayas and Jobicy (remote jobs, official APIs; Jobicy is
  mostly senior), only in the Asus `sources.toml`, no deploy; first run 12-17 01:00. They
  share the 500 ads. Off again: `enabled = false` (copy without them:
  `sources.toml.before-remote`). Rollback to code older than a site: also take its
  `[sources.…]` block out of `sources.toml`. dreamjob.hu and cvonline.hu are forbidden by
  their terms, on by my choice.
- **Known:** a town in the title ("… - Kecskemét", cvonline.hu) or a job in three towns
  (ALDI, Dev Radar) shows as several cards. Dev Radar cuts long ads at 4,000 characters.
- **Next sites:** No Fluff Jobs (IT, ~350; how to read past 100 is unsolved); workly.hu and
  Zyntern (juniors; terms and size not checked). Not LinkedIn/Indeed; no alert emails.
- **Mine, in the app:** Filters hidden words `lakatos`, `hegesztő`.
- **Left as it is by choice:** the degree rule (MATE without an end year counts as a degree).
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342.
- **Not yet checked on the phone:** a CV approved by itself.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; the master CV says
  "Microsoft 365 (World…": Word; profession.hu salary (nettó ~600 000); a profile photo.
  Results in the master CV.
- **Graph current:** `/graphify . --update` at `fb39250` plus this note (6,707 nodes, 358
  groups); top bridge still `create_app()` (see "Some day"). In an update, read **all** the
  code files again (free), not only the changed ones: else their links to the rest go.
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

## 2026-12-16 — Where we are (2026-12-16, more job sites)

- **Live:** server `9c861ac` on the Asus since 2026-12-15 ~23:00 (schema 25, no migration;
  tests 2932 on the Asus). App `270b289` on the phone (release). Both repos pushed. `main`
  `3ed8bab` is newer than the Asus. `.env`: AI cap $10.
- **New sites, on** (`docs/superpowers/specs/2026-12-15-more-sites-design.md`,
  `…-devradar-source-design.md`): dreamjob.hu and cvonline.hu (forbidden by their terms, on
  by my choice, searched by my picked jobs) and Dev Radar (official interface, all ~750 IT
  jobs). Rollback: the older code **and** their `[sources.…]` blocks out of `sources.toml`.
- **Built, off:** Himalayas and Jobicy (remote jobs, official APIs; tests 2974 here).
  Himalayas maybe later; Jobicy is mostly senior.
- **First: check the night run of 12-16** (`uv run --frozen job-finder runs --limit 3` on the
  Asus): did each new site answer, how many new jobs, did it end in time? Then the top of my
  Feed for junk, and whether 150 ads a night is still enough (an ad costs ~$0.0002).
- **Known:** a town in the title ("… - Kecskemét", cvonline.hu) or a job in three towns
  (ALDI, Dev Radar) shows as several cards. Dev Radar cuts long ads at 4,000 characters.
- **Next sites:** No Fluff Jobs (IT, ~350; how to read past 100 is unsolved); workly.hu and
  Zyntern (juniors; terms and size not checked). Not LinkedIn/Indeed; no alert emails.
- **Mine, in the app:** Filters hidden words `lakatos`, `hegesztő`; "accountant" is picked
  but `könyvel*` is hidden: drop one of the two.
- **Left as it is by choice:** the degree rule (MATE without an end year counts as a degree).
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342.
- **Not yet checked on the phone:** a CV approved by itself.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; the master CV says
  "Microsoft 365 (World…": Word; profession.hu salary (nettó ~600 000); a profile photo.
  Results in the master CV.
- **Graph current:** `/graphify . --update` at `3ed8bab` plus this note (6,769 nodes, 376
  groups); top bridge still `create_app()` (see "Some day").
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

## 2026-12-15 — Where we are (2026-12-15, looser search matches go down)

- **Live:** server `779fac6` on the Asus since 2026-12-15 (schema 25, no migration since
  12-14; tests 2832 on the Asus). App `270b289` on the phone (release). Both repos pushed.
  `.env`: AI cap $10.
- **Built today, last:** an ad one of my searches found that is none of my jobs gets −4
  (was 0; −8 when no search of mine found it): profession.hu's search is loose and brought
  in body repairers and welders (`FoundNotMyJobs`; job-list spec, call 5a). "IT
  szerviztechnikus" is a name of the IT technician job. Checked on the live Feed.
- **Built today, earlier:** the pay estimate (`docs/plan-pay-estimate.md`) and the Apply
  salary row (`docs/plan-salary-row.md`).
- **Mine, in the app:** Filters hidden words `lakatos`, `hegesztő`; "accountant" is picked
  but `könyvel*` is hidden: drop one of the two.
- **Left as it is by choice:** the degree rule (MATE without an end year counts as a
  degree, so no push-down). On 12-15, 20 of 97 Feed ads required a degree.
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342. Deferred minors: a list job with no code and < 5 ads skips the old
  same-title match; 2142 vs 2144 for the same developer work.
- **Not yet checked on the phone:** a CV approved by itself.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; the master CV says
  "Microsoft 365 (World…": Word; profession.hu salary (nettó ~600 000); a profile photo.
  Results in the master CV.
- **Graph current:** `/graphify . --update` at `183314a` (6,339 nodes, 343 groups); top
  bridge still `create_app()` (see "Some day").
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10), more sources (item 11).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

## 2026-12-15 — Where we are (2026-12-15, salary row and pay estimate)

- **Live:** server `5f8f2f7` on the Asus since 2026-12-15 (schema 25, no migration since
  12-14; tests 2829 on the Asus). App `270b289` on the phone (release). Both repos pushed.
  `.env`: AI cap $10.
- **Built today:** a per-job pay estimate for ads without pay (`docs/plan-pay-estimate.md`):
  85 % of the KSH 2025 average for the job's FEOR code (`data/ksh_earnings.toml`, codes on
  31 jobs in `data/jobs.toml`, every job in my searches), or the found ads' 75th percentile
  when 5+ of the same list job are >15 % off; the most specific list job wins. The Apply
  salary row (`docs/plan-salary-row.md`, spec revision after a canvas preview): only the
  net (age rule), a short note ("Bérek általában magasabbak", "A saját összeged"…), and
  "KSH átlag: ≈ … Ft nettó" for my age group; Copy still copies the gross. Checked on the phone.
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342. Deferred minors: a list job with no code and < 5 ads skips the old
  same-title match; 2142 vs 2144 for the same developer work.
- **Not yet checked on the phone:** Feed order with the push-down; a CV approved by itself.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; profession.hu salary
  (nettó ~600 000); a profile photo. Results in the master CV.
- **Graph current:** `/graphify . --update` at `74b8155` (6,312 nodes, 334 groups); top
  bridge still `create_app()` (see "Some day").
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10), more sources (item 11).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

## 2026-12-14 — Where we are (2026-12-14 evening, a day of apply features)

- **Live:** server `c925109` on the Asus since 2026-12-14 ~17:00 (schema 25; backups
  before the migrations: `job-finder-2026-12-14.db`, last at 16:46 schema 24). App
  `6a9c1a7` on the **new Android phone** (release). Both repos pushed. `.env`: AI cap $10.
- **Built today:** my tailored CVs on the Claude subscription (`docs/plan-subscription-cv.md`;
  other accounts stay on the API, fallback to the API on failure); one-tap apply
  (`docs/plan-one-tap-apply.md`); expected salary and earliest start per job
  (`docs/plan-apply-values.md`); Filters level Entry + Junior together, senior/lead/medior
  titles pushed down (8); Remove on every saved job not applied (a found one becomes a
  pass); Settings "Approve CVs automatically" (no red mark, no problem → approved, yellow
  accepted). An unfinished-degree rule was built and reverted by choice: the degree
  push-down stays 2.
- **Checks:** my ATS check on 3 real CVs: the PDFs read cleanly; the ad's skills were mostly
  missing because the master CV lacked them; I added skills to it. Idea offered, not built:
  an "ATS match" line per CV (the ad's required skills found/missing).
- **Not yet checked on the phone:** Feed order with the push-down; salary notes on real
  jobs; a CV approved by itself.
- **Graph current:** `/graphify . --update` at `3df4426` (6,249 nodes, 348 groups); top
  bridge still `create_app()` (303 edges; see "Some day").
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10), more sources (item 11). Mine, no code: results in
  the master CV.
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

## 2026-11-19 — Where we are (2026-11-19 evening, goal one clause)

- **Live:** server `4c0b2dd` on the Asus since 2026-11-19 17:51 (rollback `8c35715`;
  schema 22, no migration; worker restarted). App `814aef3` on the phone (release). Both
  repos pushed. `.env`: monthly AI cap $10.
- **Last change:** `cv-tailor-v14`: the CV goal is one clause, the broad field and growth
  fitted to the person's level, no second half from the ad; the company's name is out of
  the whole CV (`docs/plan-goal-keyboard-motion.md` §1). Checked on 5 jobs with
  `local/preview_cv.py --free`; not yet seen on a real CV on the phone.
- **Graph current:** `/graphify . --update` at `4c0b2dd` (6,059 nodes, 324 groups). Its
  top bridge is still `create_app()` (see "Some day").
- **Free CV test:** `local/preview_cv.py --free <decision ids>` runs the real prompt
  through `claude -p` (subscription, no API cost); `JOB_FINDER_TAILOR_MODEL=claude-sonnet-5-5`
  to match the Asus.
- **On hold until I say:** testers (`docs/testers.md`) and raising
  `JOB_FINDER_AI_MONTHLY_CAP_USD`; more notifications (roadmap §8 item 10), more sources
  (item 11). Also mine, no code: results in the master CV. Idea asked about (not planned):
  a new account is a tester with 5 CVs a day: about $1.70/month per tester at most on
  Sonnet, under $1 in practice; would need a count limit next to the $0.50 daily one.
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023, a tailored CV $0.015 on
  Opus (less on Sonnet), CV import/translate ~$0.026 each; swiping is free.
- **Left** (`docs/plan-minors-11-19.md` Log), each needs a phone check: a fading List/Saved
  row is still tappable; taps beside the growing shape reach the Feed; a navigation during
  the grow may drop the clip for one frame; the grow starts from the 48 dp touch target.
  Also its four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`, all 59 routes) into `APIRouter`s per
  area, its own plan (no visible change).

## 2026-11-19 — Where we are (2026-11-19 late, graph rebuilt)

- **Live:** server `8c35715` on the Asus since 2026-11-19 afternoon (rollback `d59415a`;
  schema 22, no migration). App `814aef3` on the phone (release). Both repos pushed.
  `.env`: monthly AI cap $10. All checked on both phones. Last plan:
  `docs/plan-goal-keyboard-motion.md`.
- **Graph current:** a full `/graphify .` at `3a11214` (6,036 nodes, 319 groups); a few
  older plan docs came back thinner (old ids dropped). `--update` works again from here.
  Its top bridge: `create_app()` holds all 59 routes (`web/app.py`, ~1,180 lines); split
  into `APIRouter`s per area as its own plan some day (no rush, no visible change).
- **Free CV test:** `local/preview_cv.py --free <decision ids>` runs the real prompt
  through `claude -p` (subscription, no API cost); `JOB_FINDER_TAILOR_MODEL=claude-sonnet-5-5`
  to match the Asus.
- **On hold until I say:** testers (`docs/testers.md`) and raising
  `JOB_FINDER_AI_MONTHLY_CAP_USD`; more notifications (roadmap §8 item 10), more sources
  (item 11). Also mine, no code: results in the master CV.
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023, a tailored CV $0.015 on
  Opus (less on Sonnet), CV import/translate ~$0.026 each; swiping is free.
- **Left** (`docs/plan-minors-11-19.md` Log), each needs a phone check: a fading List/Saved
  row is still tappable; taps beside the growing shape reach the Feed; a navigation during
  the grow may drop the clip for one frame; the grow starts from the 48 dp touch target.
  Also its four "Final: minor" lines.

## 2026-11-19 — Where we are (2026-11-19 evening, goal, Saved tabs, motion live)

- **Live:** server `8c35715` on the Asus since 2026-11-19 afternoon (rollback `d59415a`;
  schema 22, no migration). App `814aef3` on the phone (release). Both repos pushed.
  `.env`: monthly AI cap $10. All checked on both phones.
- **Done today** (`docs/plan-goal-keyboard-motion.md`): the CV goal broader and fitted to
  the person's level (`cv-tailor-v13`); "Make a CV automatically for saved jobs" as
  Yes | No (web and app); the text box stays above the keyboard (web `keyboard.js`, app
  `aboveKeyboard`); Saved as two tabs (To apply | Applied) with tidy rows (one status,
  one button, ⋮); app motion picked from a preview: Saved grows from its icon, a job's
  name flies, Me is a side menu from the right (no `MeKey`; its items open on the Feed).
- **Free CV test:** `local/preview_cv.py --free <decision ids>` runs the real prompt
  through `claude -p` (subscription, no API cost); `JOB_FINDER_TAILOR_MODEL=claude-sonnet-5-5`
  to match the Asus.
- **On hold until I say:** testers (`docs/testers.md`) and raising
  `JOB_FINDER_AI_MONTHLY_CAP_USD`; more notifications (roadmap §8 item 10), more sources
  (item 11). Also mine, no code: results in the master CV.
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023, a tailored CV $0.015 on
  Opus (less on Sonnet), CV import/translate ~$0.026 each; swiping is free.
- Left (each needs a phone check): a fading List/Saved row is still tappable; a navigation
  during the grow may drop the clip for one frame. Also the "Final: minor" lines in
  `docs/plan-minors-11-19.md`'s Log.

## 2026-11-19 — Where we are (2026-11-19, the iPhone check passed)

- **Live:** server `d59415a` on the Asus since 2026-11-19 11:45 (rollback `b0e019b`;
  schema 22): the deferred minors (`docs/plan-minors-11-19.md`). App `bb89b5e` on the
  phone (release variant). Both repos pushed. `.env`: monthly AI cap $10.
- **Done today:** app lint clean (`local.properties:12` now `C\:/`, git-ignored). The
  iPhone check passed on my own iPhone (same Tailscale login): Add to Home Screen (name,
  icon, full screen), nothing under the notch or the home line, no zoom on a field, Open
  PDF → Done returns, the photo picker (HEIC → upright in the circle).
- **Next (the author):** testers, one at a time (`docs/testers.md`): share the Asus, `account
  add`, send the address and the tester's steps. Before several: raise
  `JOB_FINDER_AI_MONTHLY_CAP_USD` (about $10–15) and restart `job-finder-worker`.
- **Graph update postponed:** `graphify-out/graph.json` is the pre-merge graph; run a full
  `/graphify .` later (`--update` would think the files are done; a forced write may be
  needed).
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023 with the batch and
  caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026
  each; swiping is free. No ad-text trimming (not worth it, decided 2026-11-19).
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the "Final: minor" lines and
  the four app items (each needs a phone check) in `docs/plan-minors-11-19.md`'s Log.

## 2026-11-19 — Where we are (2026-11-19 11:50, the deferred minors deployed)

- **Live:** server `d59415a` on the Asus since 2026-11-19 11:45 (rollback `b0e019b`;
  schema 22, no migration): the deferred minors (`docs/plan-minors-11-19.md`). App
  `bb89b5e` on the phone (release variant; Undo eases the covered card back, checked).
  Both repos pushed. `.env`: monthly AI cap $10.
- **Proven this morning:** `anthropic` 2.x works: night run #44 `ok`, AI 407, searches
  ended 05:24. profession.hu never refused in the last 200 runs. Run #45 (01:04:58,
  0 searches, nothing in the journal) was most likely a hand-typed `enrich`: harmless.
- **Next (the author, one at a time):**
  1. App lint: `local.properties:12` wants `C\:/` in `storeFile` (git-ignored, mine).
  2. The iPhone check (Add to Home Screen, notch, no zoom on a field, Open PDF → Done,
     the photo picker); then testers.
- **Graph update postponed:** `graphify-out/graph.json` is the pre-merge graph; run a full
  `/graphify .` later (`--update` would think the files are done; a forced write may be
  needed).
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023 with the batch and
  caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026
  each; swiping is free. No ad-text trimming (not worth it, decided 2026-11-19).
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the "Final: minor" lines and
  the four app items in `docs/plan-minors-11-19.md`'s Log.

## 2026-11-19 — Where we are (2026-11-19, the deferred minors merged, not deployed)

- **Live:** server `b0e019b` on the Asus (rollback `8362893` = tag `v1.0.0`; schema 22):
  `anthropic` 2.8.0, its real API call still unproven until the night run. App `a637ed3`
  on the phone (release variant). `.env`: monthly AI cap $10.
- **Merged on `main`, not pushed or deployed:** server `4cfe99e` and app `bb89b5e`, the
  deferred minors (`docs/plan-minors-11-19.md`, no schema change): a batch that can't
  start reads live; limits count the request's likely cost; a bad `.env` limit stops the
  CLI with one line; the worker resends a mirror or filters draft the daily limit refused
  the day before (Filters says why it's empty); the cost message survives a clock change;
  exact pay rounding; test-kit and CI fixes. App: Undo eases the covered card back.
- **Next (the author, one at a time):**
  1. Asus, from `/srv/job-finder`: `uv run job-finder runs --limit 3`: the night run
     `ok`, `AI facts` above 0, `failed 0, errors 0` (proves `anthropic` 2.x). If the AI
     calls fail: roll back to `8362893` (`git checkout`, `uv sync --frozen`, restart web
     and worker).
  2. Asus: `uv run job-finder runs --limit 200 | grep -i refused`: was profession.hu ever
     blocked? (No output: never.)
  3. Deploy the minors: push `main` here, then on the Asus `git pull`, `uv sync --frozen`,
     restart web and worker (no migration).
  4. App: build the release and check Undo on the phone (the covered card shrinks back in
     250 ms). App lint fails on `main` too: `local.properties:12` wants `C\:/` in
     `storeFile`.
  5. The iPhone check (Add to Home Screen, notch, no zoom on a field, Open PDF → Done, the
     photo picker); then testers.
- **Graph update postponed:** `graphify-out/graph.json` is the pre-merge graph; run a full
  `/graphify .` later (`--update` would think the files are done; a forced write may be
  needed).
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023 with the batch and
  caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026
  each; swiping is free. No ad-text trimming (not worth it, decided 2026-11-19).
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the "Final: minor" lines and
  the four app items in `docs/plan-minors-11-19.md`'s Log.

## 2026-11-19 — Where we are (2026-11-19 01:10, `main` deployed, `anthropic` 2.x waits for a real call)

- **Live:** server `main` `b0e019b` on the Asus since 2026-11-19 ~01:00 (rollback
  `8362893` = tag `v1.0.0`; schema 22, no migration): `anthropic` 2.8.0 (API version
  2026-10-21; no code change needed), the minor-and-patch group. 2576 tests passed on the
  Asus; web and worker restarted. App `main` `a637ed3` on the phone as the **release**
  variant. `.env`: monthly AI cap $10.
- **Not yet proven:** a real API call on `anthropic` 2.x. `uv run job-finder enrich
  --limit 1` read 0 ads (nothing unread, 78 skipped by card rules), so no call was made.
  The night run (01:00, started on the new code) is the test.
- **Done 2026-11-18/19 night:** `main`'s CI was red (one unformatted test); two WebKit
  e2e tests read an animation too early (now sample every frame / wait for the grow);
  the e2e job runs in Playwright's image (tag = Playwright in `uv.lock`), so no apt
  (WebKit ~4 min, was 15–30+); Dependabot #1–#7 merged; #8 (Python 3.15) closed and
  Dependabot skips new Python minors/majors for the Docker image.
- **Next (the author, Asus window):** in the morning `uv run job-finder runs --limit 3`:
  the night run `ok`, `AI facts` above 0 with `failed 0, errors 0` (proves `anthropic`
  2.x), no "end after 05:30" warning. On the Asus every command is `uv run job-finder …`
  from `/srv/job-finder`. If the AI calls fail: roll back to `8362893` (`git checkout`,
  `uv sync --frozen`, restart web and worker). Then the iPhone check (Add to Home Screen,
  notch, no zoom on a field, Open PDF → Done, the photo picker).
- **Then:** testers (IT after the iPhone check; others can come, the 3c checks pass).
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023 with the batch and
  caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026
  each; swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the "Final: minor" lines and
  the four app items in `docs/plan-minors-11-19.md`'s Log.

## 2026-11-19 — The deferred minors (built, not deployed)

- **Server `feat/minors-11-19`** (not merged; plan `docs/plan-minors-11-19.md`, no schema
  change): a batch that can't start reads the ads one at a time, unanswered ads are
  counted in the log; the limits count the request's likely cost (`EXPECTED_USD`); a
  bad `.env` limit stops the CLI with one line; the worker resends a mirror or filters
  draft refused for the daily limit the next day, and Filters says why it's empty; the
  cost message's 24 h survive a clock change and name non-credit failures;
  `convert_pay()` in exact fractions (a half rounds up); test kinds from the syntax tree,
  a lone e2e node id runs, e2e server output to a file, CI once per same-repo PR, a
  trailing `/* */` in a migration.
- **App `feat/minors-11-19`** (`bb89b5e`, not merged): Undo eases the covered card back
  to 0.95 (phone check), the catch-up test, honest `holdFor()`/`growClose()` docs.
- **Decided:** no ad-text trimming (a 3,000-character cut saves ~3% and drops pay at
  the end of 29 of 100 ads).
- **App lint fails on `main` too:** `local.properties:12` wants `C\:/` in `storeFile`.

## 2026-11-18 — Where we are (late night, v1.0.0 deployed, the app a release build)

- **Live:** server `8362893` = tag `v1.0.0` (schema 22) on the Asus (rollback `0fcfbbc`):
  OpenAPI (`docs/api/openapi.json`), Docker for trying it (`docs/docker.md`), the
  security review (`docs/security-review.md`), the README's engineering checklist, the
  deferred minors. `.env`: monthly AI cap $10. App `main` `a637ed3` on the phone as the
  **release** variant (own key, named in `local.properties`; baseline profile; TalkBack
  headings): install with Build Variants → release. Details: `docs/history.md`.
- **Done 2026-11-18:** the 3c fact checks (14 of 14, two non-IT ads added), the AI cap,
  13's (1)–(9), the weekly CI audit, the baseline profile.
- **Next (the author):** the morning after, `job-finder runs` should show the night run
  `ok` (and no "end after 05:30" warning); the iPhone check (Add to Home Screen, notch,
  no zoom on a field, Open PDF → Done, the photo picker). Dependabot PRs: merge after CI;
  not the Docker one to Python 3.15 (the app is on 3.12).
- **Then:** testers (IT after the iPhone check; others can come, the 3c checks pass).
- **Cost ideas left:** trimming the ad text (the fact checks now allow it).
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023 with the batch and
  caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026
  each; swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the lists in the history
  entries "Batch ad reads deployed" and "Where we are (the daily AI limit)" (batch
  errors, `convert_pay()` rounding, the cost message's window, the daily limit's, the
  Logs of five plans).

## 2026-11-18 — Where we are (night, the job list deployed on the server and the phone)

- **Live:** server `6d2b599` (schema 22) on the Asus (rollback `88d33c7` + the backup
  `job-finder-2026-11-18.db`): the job list, prompt caching (checked: reads > writes, about
  $0.00023 per ad), the engineering notes (restore drill OK). `jobs migrate --apply` done.
  New Anthropic key in `.env` (the old one gave 401). App `main` `d4d8193` on the phone
  (rollback `f7a551d`): the job list, shimmer, the title flying Feed → detail; checked.
  Details: `docs/history.md`.
- **Also live:** `b249119` ("operations" alone is no job), web and worker restarted.
- **Next (the author):** the morning after,
  `job-finder runs` should show the night run `ok`; the iPhone check (Add to Home Screen,
  notch, no zoom on a field, Open PDF → Done, the photo picker); the 3c fact checks
  (`job-finder enrich --limit 200`, `uv run python local/fact_checks.py`, checks for two
  non-IT ads); raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15).
- **Then:** testers (IT after the iPhone check, others after the 3c checks).
- **Cost ideas left:** trimming the ad text (needs the fact checks).
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch, about
  $0.00023 with the batch and caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile (needs the phone); 13's (5)–(9)
  and the README checklist; the CI audit on a weekly schedule.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the lists in the history
  entries "Batch ad reads deployed" and "Where we are (the daily AI limit)" (batch
  errors, `convert_pay()` rounding, the cost message's window, the daily limit's, the
  Logs of five plans). The CLAUDE.md list was fixed 2026-11-18 (`feat/eng-notes-2`, app
  `fix/minors`); the app's night-mode change wants a look on the phone (paste toolbar).

## 2026-11-18 — Deployed: v1.0.0, the AI cap, the fact checks, the app as a release build

- **Server:** `8362893` deployed on the Asus (rollback `0fcfbbc`; no schema change),
  2576 tests on the Asus, web and worker restarted; tagged `v1.0.0`. `.env` now sets
  `JOB_FINDER_AI_MONTHLY_CAP_USD=10` (the line was missing: the default $5 applied).
- **3c fact checks:** `enrich` runs #42 and #43 read the 440 ads waiting for
  `extract-v7` (0 failed, about $0.10); `local/fact_checks.py`: 14 of 14, with three
  new checks outside IT (#671 retail: B licence and certificate of good conduct, no
  language; #613 customs: English required, German an advantage, at least 2 years).
- **App:** release signing (the key `C:\Users\laube\keys\job-finder-release.jks`,
  named in the git-ignored `local.properties`; keep a copy of it and its password) and a
  baseline profile recorded on the phone (`:baselineprofile`, `gradlew.bat
  :app:generateBaselineProfile`). `main` merged and on the phone as the **release**
  variant (the debug app uninstalled first: a different key). From now on install the
  `release` build variant. Checked: smooth; Paste toolbar follows the app's theme.

## 2026-11-18 — Engineering notes (5)–(9), the README checklist and the deferred minors (built)

- **Server `feat/eng-notes-2`** (merged into `main`, not deployed yet): CI's audit also
  runs every Monday; `docs/api/openapi.json` + `job_finder.web.openapi` (a test keeps
  it equal to the routes); version 1.0.0 and `CHANGELOG.md` (tag `v1.0.0` once it is
  deployed); `Dockerfile`, `compose.yaml`, `docs/docker.md`, a CI job that builds and
  starts the image; `docs/security-review.md`; the README's engineering checklist (and
  its stale numbers: 01:00 timer, 2,500 tests, the load test fixed).
- **Security review found:** Docker's Tailscale in userspace mode let a tailnet device
  reach `:8765` past `tailscale serve` and set its own login (fixed: kernel mode; the
  Asus was never affected); an alert link's host only had to *end* in `profession.hu`
  (fixed: the host or a subdomain).
- **Minors fixed (server/web):** `show` ranks with `found_by`; a warning when the night's
  pages don't fit by 05:30 (stored with the run); the night slows only profession.hu
  (`PoliteFetcher.slow_down()`); `jobs migrate` skips disabled searches and warns about a
  job type rule; tests of a shared keyword and of the cap under the write lock (the old
  `MAX_ACCOUNT_SEARCHES`/`PAGES` gone); Discord `allowed_mentions`; Filters (focus kept,
  the server's lengths, no "more than one rule" at 0, "angol" beside English no reload);
  Saved (rows `<h3>`, Back to the row, padding, a failed List save keeps the Undo);
  CV contact/summary all or nothing (`/api/cv/{id}/fields`); the photo (0.3 floor, encode
  error, repaint on resize); Add counts code points; the card's left edge opens; the zoom
  test reaches three more pages; small doc and test gaps.
- **App `main` `b6aa181`** (pushed, not on the phone yet; rollback `d4d8193`): TalkBack
  headings and the CV sections' state (`feat/talkback`); My searches after a 404 and the
  "added" line, Filters at 0 hidden, notifications in the app's language on Android
  8–12, the night mode follows the app's theme (paste toolbar), Add counts code points
  (`fix/minors`).

## 2026-11-18 — The job list, prompt caching and the engineering notes deployed

- **Merged:** server `feat/engineering-notes` and `feat/prompt-caching` into `main`
  (`6d2b599`; no conflicts, 2554 tests, e2e 49, performance 2); Android
  `feat/motion-shimmer` into `main` (`d4d8193`, checks clean).
- **Deployed:** server `6d2b599` (schema 20 → 22) on the Asus (rollback `88d33c7` with
  the backup `job-finder-2026-11-18.db` taken first). Units reinstalled (backup 00:30,
  `collect --night` 01:02, the new restore-drill timer, 1st of the month 00:45). The
  restore drill by hand: OK, every count equal to the live DB.
- **`jobs migrate --apply`:** the default account's keywords and job types became 8
  picked jobs; the old Filters groups "software development", "data / data analysis",
  "network" matched nothing and were dropped; "IT operations" also picked "operations
  manager" (fixed in `b249119`: "operations" alone is a generic word). The author fixed
  the list on the phone.
- **API key:** runs #37 (low credit) and #38 (HTTP 401) failed in the AI step; a new key
  in `.env`, then `enrich` runs #40 and #41 ok. Caching checked live: cache reads 18,110
  vs writes 3,622; about $0.00023 per ad read.
- **Also deployed:** `b249119` (web and worker restarted); the app `main` `d4d8193` on the
  phone through Android Studio (rollback `f7a551d`), checked: My searches, shimmer, the
  title flying to the detail with a long title.

## 2026-11-18 — Where we are (the job list merged; three branches waiting)

- **Live:** unchanged, server `88d33c7` (schema 20) on the Asus (rollback `a19332f`).
  App `main` `f7a551d` on the phone (rollback `4e8720e`). Details: `docs/history.md`.
- **Merged, NOT deployed:** one job list in My searches (server `main` `0eda7a5`, schema
  21; Android `main` `a3fecf7`; design `docs/superpowers/specs/2026-11-18-job-list-design.md`,
  plan `docs/superpowers/plans/2026-11-18-job-list.md`). Fresh review done, its 4
  important findings fixed (feed speed with 15 jobs, loose names, found-by spares −8
  only, backup at 00:30).
- **Deploy it (the author):** server and app the same day; reinstall the units (backup
  00:30, `collect --night` 01:00); `job-finder jobs migrate` (read the dry run: disabled
  searches, any hand-written `role_families` file), then `--apply`. Expect one re-read of
  the open ads (the family hash leaves the prompt version).
- **Branches waiting for my merge** (each reviewed by a fresh reviewer, fixes in, pushed):
  server `feat/engineering-notes` (worktree `../job-finder-eng`: pip-audit + Dependabot,
  4 vulnerable packages upgraded incl. pypdf 6→7, nosniff + Referrer-Policy, JSON logs,
  `job-finder restore-drill` + monthly timer + `docs/restore.md`); server
  `feat/prompt-caching` (worktree `../job-finder-cache`: 1 h cache mark on the ad
  reader's system prompt, migration 0022, cache tokens priced everywhere; after a live
  run `job-finder usage --days 1` should show reads > writes); Android
  `feat/motion-shimmer` (shimmer placeholders, the title flying Feed → detail; check a
  long title on the phone). Both server branches touch `cli.py`: merge one, rebase the other.
- **Next (the author):** the iPhone check (Add to Home Screen, notch, no zoom on a field,
  Open PDF → Done, the photo picker); top up the API credit, then the 3c fact checks
  (`job-finder enrich --limit 200`, `uv run python local/fact_checks.py`, checks for two
  non-IT ads); raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15).
- **Then:** testers (IT after the iPhone check, others after the 3c checks).
- **Cost ideas left:** trimming the ad text (needs the fact checks).
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile (needs the phone); 13's (5)–(9)
  and the README checklist; the CI audit on a weekly schedule.
- Deferred minors from the job list: `job-finder show` ranks without `found_by`; no
  warning when the night's pages don't fit by 05:30; `pace()` slows every source on the
  shared fetcher; `jobs migrate` takes disabled searches and doesn't warn about a
  `role_families` file; no test of two accounts sharing a keyword; the double +3/−8
  until migrate runs.
- Deferred minors: `test_settings_speaks_hungarian` checks one word; the history entries
  "Batch ad reads deployed" and "Where we are (the daily AI limit)"; from the Filters form:
  a field loses focus after a refused save (the iPhone keyboard closes), "more than one
  rule" shows with 0 hidden, "angol" beside "English" saves and reloads for nothing,
  every field allows 60 characters (server: 80 for a place, 40 for a language); from
  Saved/Applied: a failed List save hides the earlier decision's message, the per-account
  detail test checks only the fallback title, Saved's group and row headings are both
  `<h2>`, Back from an added job's detail reloads Saved at the top, that page's double
  side padding; from the CV: contact/summary save field by field (a refused second field
  leaves the first saved), "nothing changed" compares with the page as loaded. From the
  iPhone design: My searches (web and app) keeps a chip after a 404 remove, its cap
  check isn't under `BEGIN IMMEDIATE`, disabled CLI searches count toward the 5; a block
  on one keyword still stops the whole source; Discord alerts don't set
  `allowed_mentions`; the photo JPEG loop steps once below 0.3, no redraw when the crop
  dialog resizes, a failed encode says "offline"; "too long" on Add counts UTF-16
  units; a tap in the card's left 24 px doesn't open it; the zoom test misses the CV
  edit, tailored CV and Saved heading pages; `ai.py`'s version comment stops at v5,
  `docs/usage.md` doesn't list `qualifications_*`; on Android 8–12 notifications use
  the phone's language; Android's "added" line stays after a later refusal; the AppCompat
  DayNight theme makes the paste toolbar follow the phone's dark mode.

## 2026-11-18 — Where we are (the iPhone design built and deployed)

- **Live:** server `88d33c7` (schema 20) on the Asus (rollback `a19332f`, same schema).
  App `main` `f7a551d` on the phone (rollback `4e8720e`). Details: the top of `docs/history.md`.
- **Just done, deployed:** every part of the iPhone design
  (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`): 3 step 5 (photo crop,
  Paste, View CV), 3b My searches (web + Android; at most 5 keywords, 1–2 pages, plain
  job-title characters only), 3c ads read in any field (prompt `extract-v7`,
  qualifications), 4 iOS Safari (WebKit as iPhone in CI, Home Screen meta, edge drags,
  motion), 5 `docs/testers.md`, 6 Android in Hungarian + Language in Settings. Plans in
  `docs/superpowers/plans/2026-11-17-*` and `2026-11-18-android-hu-en-searches.md`.
  Checked on the phone: Language both ways (app, Feed, web), My searches, the web's crop.
- **In progress (2026-11-18 night): one job list in My searches** (design
  `docs/superpowers/specs/2026-11-18-job-list-design.md`, approved; plan
  `docs/superpowers/plans/2026-11-18-job-list.md`, its "Progress" section says exactly
  where to continue). Branch `feat/job-list`, pushed, not merged: Tasks 1–3 done, Task 4
  committed unchecked. Continue there; don't deploy it before it is finished.
- **Next (the author, 2026-11-18):** the iPhone check (Add to Home Screen, notch, no
  zoom on a field, Open PDF → Done, the photo picker); top up the API credit, then the 3c
  fact checks: `könyvelő` is already in My searches, so after a run with credit:
  `job-finder enrich --limit 200`, `uv run python local/fact_checks.py`, add checks for
  two non-IT ads. If a hand-written preferences file is used on the Asus: add
  `qualifications_required`/`_preferred` to its "my skills" `in` list and re-import.
- **To check:** `job-finder usage --days 1` shows `extract_batch` rows and a Sonnet
  `cv_tailor` row; the 07:00 cost message in Discord; raise the monthly cap
  (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15) before testers come. Optional: WebKit tests
  locally need `sudo uv run playwright install-deps webkit` once.
- **Then:** testers can start (IT after the iPhone check, others after the 3c checks).
- **Cost ideas left** (from the 6 cost cuts): prompt caching and trimming the ad text;
  not started.
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile, 12's other leftovers (the title
  flying into the detail, shimmer); 13 the engineering notes.
- Deferred minors: `test_settings_speaks_hungarian` checks one word; the history entries
  "Batch ad reads deployed" and "Where we are (the daily AI limit)"; from the Filters form:
  a field loses focus after a refused save (the iPhone keyboard closes), "more than one
  rule" shows with 0 hidden, "angol" beside "English" saves and reloads for nothing,
  every field allows 60 characters (server: 80 for a place, 40 for a language); from
  Saved/Applied: a failed List save hides the earlier decision's message, the per-account
  detail test checks only the fallback title, Saved's group and row headings are both
  `<h2>`, Back from an added job's detail reloads Saved at the top, that page's double
  side padding; from the CV: contact/summary save field by field (a refused second field
  leaves the first saved), "nothing changed" compares with the page as loaded. From the
  iPhone design: My searches (web and app) keeps a chip after a 404 remove, its cap
  check isn't under `BEGIN IMMEDIATE`, disabled CLI searches count toward the 5; a block
  on one keyword still stops the whole source; Discord alerts don't set
  `allowed_mentions`; the photo JPEG loop steps once below 0.3, no redraw when the crop
  dialog resizes, a failed encode says "offline"; "too long" on Add counts UTF-16
  units; a tap in the card's left 24 px doesn't open it; the zoom test misses the CV
  edit, tailored CV and Saved heading pages; `ai.py`'s version comment stops at v5,
  `docs/usage.md` doesn't list `qualifications_*`; on Android 8–12 notifications use
  the phone's language; Android's "added" line stays after a later refusal; the AppCompat
  DayNight theme makes the paste toolbar follow the phone's dark mode.

## 2026-11-17 — Where we are (Part 3 step 4 built)

- **Live:** server `a19332f` (schema 20) on the Asus (rollback `0e55b28`, same schema).
  App `main` `4e8720e` (rollback `1af40a1`). Details: the top of `docs/history.md`.
- **Just built, not deployed:** Part 3 step 4: the web's CV in one language (EN | HU,
  folded sections, ✎ Edit on its own page, + Add, Retry; the tailored CV folds the same
  way, a draft's field opens an editor) (`docs/superpowers/plans/2026-11-17-web-cv-one-language.md`).
  `main` `34263d8`, pushed. No migration.
- **Next (the author):** deploy (`git pull`, `uv sync --frozen`, restart `job-finder-web`),
  then the phone check in the plan's Task 4. Then Part 3 step 5: anything else found by
  comparing each Android screen with its web page.
- **To check:** top up the API credit; then `job-finder usage --days 1` on the Asus shows
  `extract_batch` rows and a Sonnet `cv_tailor` row; the 07:00 cost message in Discord;
  raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15) before testers come.
- **The iPhone design** (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`):
  Parts 0, 1, 2 and 3 steps 1–4 done. Left: 3 step 5, 3b, 3c, 4, 5, 6. IT testers can
  start after 3b, others after 3c. Part 4 so far: only `viewport-fit=cover` and `100dvh`.
  The author asked (2026-11-17) to build these straight through, stopping only for
  decisions.
- **Cost ideas left** (from the 6 cost cuts): prompt caching and trimming the ad text;
  not started.
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception). Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile, 12's other leftovers (the title
  flying into the detail, shimmer); 13 the engineering notes.
- Deferred minors: `test_settings_speaks_hungarian` checks one word; the history entries
  "Batch ad reads deployed" and "Where we are (the daily AI limit)"; from the Filters form:
  a field loses focus after a refused save (the iPhone keyboard closes), "more than one
  rule" shows with 0 hidden, "angol" beside "English" saves and reloads for nothing,
  every field allows 60 characters (server: 80 for a place, 40 for a language); from
  Saved/Applied: a failed List save hides the earlier decision's message, the per-account
  detail test checks only the fallback title, Saved's group and row headings are both
  `<h2>`, Back from an added job's detail reloads Saved at the top, that page's double
  side padding; from the CV: contact/summary save field by field (a refused second field
  leaves the first saved), "nothing changed" compares with the page as loaded.

## 2026-11-17 — Where we are (after midnight, the phone-check fixes deployed)

- **Live:** server `a19332f` (schema 20) on the Asus (rollback `0e55b28`, same schema).
  App `main` `4e8720e` (rollback `1af40a1`). Details: the top of `docs/history.md`.
- **Just done, deployed:** Part 3 step 3: Saved split into Saved and Applied, List's 4 s
  "Liked · Undo" message, an added job's own detail page
  (`docs/superpowers/plans/2026-11-17-web-saved-applied.md`); checked on the phone.
- **Fixed and deployed (the author's phone check):** the Cards | List switch stays
  centred in List; Filters only from Me (Back goes to Me); Settings' card is "CVs for
  jobs", not "Master CV". Me's photo card keeps its "Master CV" heading (the author).
- **Next:** a plan for Part 3 step 4: the master CV one language at a time.
- **To check:** top up the API credit; then `job-finder usage --days 1` on the Asus shows
  `extract_batch` rows and a Sonnet `cv_tailor` row; the 07:00 cost message in Discord;
  raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15) before testers come.
- **The iPhone design** (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`):
  Parts 0, 1, 2 and 3 steps 1–3 done. Left: 3 steps 4–5, 3b, 3c, 4, 5, 6. IT testers can
  start after 3b, others after 3c. Part 4 so far: only `viewport-fit=cover` and `100dvh`.
  The author asked (2026-11-17) to build these straight through, stopping only for
  decisions.
- **Cost ideas left** (from the 6 cost cuts): prompt caching and trimming the ad text;
  not started.
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception). Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile, 12's other leftovers (the title
  flying into the detail, shimmer); 13 the engineering notes.
- Deferred minors: `test_settings_speaks_hungarian` checks one word; the history entries
  "Batch ad reads deployed" and "Where we are (the daily AI limit)"; from the Filters form:
  a field loses focus after a refused save (the iPhone keyboard closes), "more than one
  rule" shows with 0 hidden, "angol" beside "English" saves and reloads for nothing,
  every field allows 60 characters (server: 80 for a place, 40 for a language); from
  Saved/Applied: a failed List save hides the earlier decision's message, the per-account
  detail test checks only the fallback title, Saved's group and row headings are both
  `<h2>`, Back from an added job's detail reloads Saved at the top, that page's double
  side padding.

## 2026-11-17 — The web's CV in one language (built)

- Part 3 step 4 of the iPhone design, on branch `feat/web-cv-one-language`, merged to
  `main`. The Master CV page shows one language with an EN | HU switch (`?language=`, a
  cookie remembers it), sections fold one at a time ("2 jobs", a ⚠ when something needs a
  look), each item has a visible Edit opening `/cv/{id}/edit` (Save sends only changed
  fields; nothing changed sends nothing), + Add, Remove on the edit page, the mirror's
  Retry and notes; Back goes to Me and upload moved last, as Android. The tailored CV
  page folds the same way (⛔/⚠ per section) and a draft's field opens one editor dialog.
  No migration, no API change. Final review: a self-review (no reviewer agent this time);
  one guard added (the dialog's answer reset on each opening, for Safari). Plan
  `docs/superpowers/plans/2026-11-17-web-cv-one-language.md`.

## 2026-11-17 — Three fixes from the phone check deployed

- **Deployed:** server `a19332f` on the Asus (rollback `0e55b28`; no schema change; only
  `job-finder-web` restarted). The Cards | List switch stays centred in List (the page is
  a flex column in Cards, a block in List); the Feed's top bar no longer links Filters
  (Android has it in Me only), so Filters' Back goes to Me; Settings' card is "CVs for
  jobs" ("Önéletrajzok az állásokhoz"), not "Master CV"; Settings' Back says "Back".
  2393 tests passed on the dev PC. Me's photo card keeps "Master CV" (the author).

## 2026-11-17 — The web's Saved and Applied deployed

- **Deployed:** server `0e55b28` on the Asus (rollback `22ea022`; no schema change, no
  backup needed; web and worker restarted, 2390 tests passed there). Checked on the
  phone. The author's phone check found three things to fix: the Cards | List switch
  jumps left in List, the Feed still has the Filters icon, Settings' "Master CV" heading.

## 2026-11-17 — The web's Saved and Applied (built)

- Part 3 step 3 of the iPhone design, merged to `main` `0e55b28` and pushed. Saved is two
  headed groups (`display.saved_groups()`, Claude wrote it at the author's request):
  Saved in the server's order, then Applied newest first; Mark applied reloads so the
  row moves. List's always-there Undo became a 4 s "Liked" / "Passed" message with Undo
  (`detail.js`; it stays when no row is left); Cards unchanged (it already had Undo, which
  Android copied). A hand-added job opens `/saved/job/{posting_id}` (`saved_job.html`,
  `_job.html`'s new `detail_body`, no decision bar, no "Open the ad" without a link); a
  found job still opens its ad. Final review (fresh reviewer): one Important fix, a
  link-less added job was titled "the site". No migration, no API change. Plan
  `docs/superpowers/plans/2026-11-17-web-saved-applied.md`.

## 2026-11-17 — Where we are (the web's Filters form, late night)

- **Live:** server `1bfb2dd` (schema 20) on the Asus (rollback `eb4464d`, same schema).
  App `main` `4e8720e` (rollback `1af40a1`). Details: the top of `docs/history.md`.
- **Just done, deployed:** Part 3 step 2: the web's Filters is the five-section form
  as on Android (`docs/superpowers/plans/2026-11-17-web-filters-form.md`); checked on
  the phone.
- **Next:** a plan for Part 3 step 3: Saved split into Saved and Applied, a permanent
  Undo on the Feed card, a short undo message, a detail view from Saved.
- **To check:** top up the API credit; then `job-finder usage --days 1` on the Asus shows
  `extract_batch` rows and a Sonnet `cv_tailor` row; the 07:00 cost message in Discord;
  raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15) before testers come.
- **The iPhone design** (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`):
  Parts 0, 1, 2 and 3 steps 1–2 done. Left: 3 steps 3–5, 3b, 3c, 4, 5, 6. IT testers can
  start after 3b, others after 3c. Part 4 so far: only `viewport-fit=cover` and `100dvh`.
- **Cost ideas left** (from the 6 cost cuts): prompt caching and trimming the ad text;
  not started.
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception). Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile, 12's other leftovers (the title
  flying into the detail, shimmer); 13 the engineering notes.
- Deferred minors: `test_settings_speaks_hungarian` checks one word; the history entries
  "Batch ad reads deployed" and "Where we are (the daily AI limit)"; from the Filters form:
  a field loses focus after a refused save (the iPhone keyboard closes), "more than one
  rule" shows with 0 hidden, "angol" beside "English" saves and reloads for nothing,
  every field allows 60 characters (server: 80 for a place, 40 for a language).

## 2026-11-17 — The web's Filters form deployed

- **Deployed:** server `1bfb2dd` on the Asus (rollback `eb4464d`; no schema change, no
  backup needed; web and worker restarted, 2374 tests passed there). Checked on the
  phone: a title word changed in Filters and the Feed followed.

## 2026-11-17 — The web's Filters as a form (built, not deployed)

- Part 3 step 2 of the iPhone design, merged to `main` `8d04adc` and pushed. `/filters`
  is the five-section form as Android's (Where, Job types, My level, Languages I speak,
  Hide titles with), the CV banner with "Looks right" and the hidden count; the rule list
  is gone (the API still returns it). `filters.js` POSTs the whole form for each change
  and reloads; a refusal shows under its section. `rank.form.FormError` gives the form's
  refusals a catalogue key, so they come in the person's language (final review's one
  Important finding). `language_label()` (Claude wrote it at the author's request) shows
  language chips as "angol" in Hungarian. No migration. Plan
  `docs/superpowers/plans/2026-11-17-web-filters-form.md`.

## 2026-11-17 — Where we are (the web's Settings page, night)

- **Live:** server `eb4464d` (schema 20) on the Asus (rollback `39ca94e`, same schema).
  App `main` `4e8720e` (rollback `1af40a1`). Details: the top of `docs/history.md`.
- **Just done:** Part 3 step 1 of the iPhone design: the web's Settings page (Pay,
  Language, CV after a like; linked from Me, Back goes to Me) and `account add` starts
  new accounts with CV after a like off (`docs/superpowers/plans/2026-11-17-web-settings-page.md`).
  The icon font is now `symbols-v2.woff2` (added the gear). `tester`'s switch is off.
- **To check:** top up the API credit; then `job-finder usage --days 1` on the Asus shows
  `extract_batch` rows and a Sonnet `cv_tailor` row; the 07:00 cost message in Discord;
  raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15) before testers come.
- **The iPhone design** (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`):
  Parts 0, 1, 2 and 3 step 1 done. Left: 3 steps 2–5, 3b, 3c, 4, 5, 6. IT testers can
  start after 3b, others after 3c. Part 4 so far: only `viewport-fit=cover` and `100dvh`.
- **Next:** a plan for Part 3 step 2: Filters as a form (the five Android sections, the
  CV-filled draft and its confirm, job types; `/api/filters/form`, `/confirm`,
  `/families`), replacing the read-only page. Each later step gets its own plan.
- **Cost ideas left** (from the 6 cost cuts): prompt caching and trimming the ad text;
  not started.
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception). Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile, 12's other leftovers (the title
  flying into the detail, shimmer); 13 the engineering notes.
- Deferred minors: `test_settings_speaks_hungarian` checks one word (could check that no
  English-only string shows); the history entries "Batch ad reads deployed" and "Where we
  are (the daily AI limit)".

## 2026-11-17 — The web's Settings page deployed

- **Deployed:** server `eb4464d` on the Asus (rollback `39ca94e`; no schema change, no
  backup needed; web and worker restarted, 2343 tests passed there, checked on the phone).
  Part 3 step 1 of the iPhone design: `/settings` (`settings.html`) holds Pay, Language
  and CV after a like, moved off Me; Me links to it, Back goes to Me. `account add`
  starts new accounts with CV after a like off (`add_account(cv_after_like=...)`; the
  column's default stays 1, existing accounts keep theirs). The icon font gained the
  gear: `symbols-v2.woff2`. The `tester` account's switch was turned off by hand.
  Plan `docs/superpowers/plans/2026-11-17-web-settings-page.md`.

## 2026-11-17 — Where we are (the batch ad reads, late evening)

- **Live:** server `39ca94e` (schema 20) on the Asus (rollback `cf9a98c`, same schema).
  App `main` `4e8720e` (rollback `1af40a1`). Details: the top of `docs/history.md`.
- **Just done:** the nightly ad reads go through one Message Batch at half price
  (`docs/superpowers/specs/2026-11-17-batch-ad-reads-design.md`); CV tailoring on the
  Asus uses Sonnet 5.5 through `.env` (code default still Opus).
- **To check:** top up the API credit; then `job-finder usage --days 1` on the Asus shows
  `extract_batch` rows and a Sonnet `cv_tailor` row; the 07:00 cost message in Discord;
  raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15) before testers come.
- **The iPhone design** (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`):
  Parts 0, 1 (daily AI limit) and 2 (HU/EN) done; 3 → 3b → 3c → 4 → 5 → 6 left. IT
  testers can start after 3b, others after 3c. Part 4 so far: only `viewport-fit=cover`
  and `100dvh` (no WebKit tests, no apple-touch-icon yet).
- **Next:** Part 3's plan, step 1: the web's Settings page (pay period, language) and
  **no automatic CV for new accounts** (`account add` sets `cv_after_like` off; the
  column's default stays 1). Until then: switch it off on the `tester` phone (Me → CV
  after like).
- **Cost ideas left** (from the 6 cost cuts): prompt caching and trimming the ad text;
  not started.
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception). Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile, 12's other leftovers (the title
  flying into the detail, shimmer); 13 the engineering notes.
- Deferred minors: the history entries "Batch ad reads deployed" and "Where we are (the
  daily AI limit)".

## 2026-11-17 — Where we are (the iPhone design, evening)

- **Live:** server `cf9a98c` (schema 20) on the Asus (rollback `224463b` with the backup
  `job-finder-2026-11-17.db`, schema 19). App `main` `4e8720e` (rollback `1af40a1`).
  Details: the top of `docs/history.md`.
- **The iPhone design** (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`):
  Parts 0, 1 (daily AI limit) and 2 (HU/EN) done; 3 → 3b → 3c → 4 → 5 → 6 left. IT
  testers can start after 3b, others after 3c. Part 4 so far: only `viewport-fit=cover`
  and `100dvh` (no WebKit tests, no apple-touch-icon yet).
- **Next:** Part 3's plan, step 1: the web's Settings page (pay period, language) and,
  added 2026-11-17, **no automatic CV for new accounts** (`account add` sets
  `cv_after_like` off; the column's default stays 1). Until then: switch it off on the
  `tester` phone (Me → CV after like).
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 (shared), a tailored CV $0.015,
  CV import/translate ~$0.026 each; swiping is free. A tester ≈ $0.50 a month, a heavy
  one ≈ $1.80. Filters draft and mirror costs not measured yet.
- **To check:** the 07:00 cost message in Discord; top up the API credit; raise the
  monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15) before testers come.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception). Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile, 12's other leftovers (the title
  flying into the detail, shimmer); 13 the engineering notes.
- Deferred minors: listed in the history entry "Where we are (the daily AI limit)".

## 2026-11-17 — Batch ad reads deployed

- **Deployed:** server `39ca94e` on the Asus (rollback `cf9a98c`; no schema change, no
  backup needed). The 07:00 collect and `job-finder enrich` now read pending ads in one
  Message Batch at half price, waiting at most 30 minutes (`poll_delay()`: 10 s, then a
  tenth of the time waited, at most 60 s). `enrich --live` reads one at a time; phone
  jobs (`worker`) stay live. Cost rows: purpose `extract_batch`, counted at half price.
  Design `docs/superpowers/specs/2026-11-17-batch-ad-reads-design.md`, plan
  `docs/superpowers/plans/2026-11-17-batch-ad-reads.md`.
- **Also 2026-11-17:** CV tailoring on the Asus switched to Sonnet 5.5 through `.env`
  (`JOB_FINDER_TAILOR_MODEL`); the code default stays Opus.
- **To check (after the API top-up):** `job-finder usage --days 1` shows `extract_batch`
  rows and a Sonnet `cv_tailor` row.
- Deferred minors: a passing API error while creating the batch marks the run failed and
  alerts (the live path counts it and goes on); errored or expired batch answers are
  dropped without a log line counting them.

## 2026-11-17 — Where we are (the daily AI limit)

- **Live:** server `cf9a98c` (schema 20) on the Asus (rollback `224463b` with the backup
  `job-finder-2026-11-17.db`, schema 19). My account `default` has its own $5 a day.
  App `main` `4e8720e`, checked on the phone (rollback `1af40a1`). Details: the top of
  `docs/history.md`.
- **Done 2026-11-17:** the design for testers on iPhone
  (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, approved: the web app
  catches up with Android, HU/EN, My searches on profession.hu, ad reading for any
  field; no native iOS app, no Mac) and its Part 1, a daily AI limit per account
  (`docs/plan-daily-limit.md`, default $0.50, `job-finder account limit`).
- **To check:** the 07:00 cost message in Discord; top up the API credit; raise the
  monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`) before testers come.
- **Done 2026-11-17:** Part 0 (the login arrives for a shared-in user: a second phone on
  its own tailnet, account `tester`) and Part 2, Hungarian and English
  (`docs/plan-languages.md`; Me → Language, per account; `account add` makes `hu`).
- **Next:** Part 3's plan, step 1 first: the web's Settings page (pay period, language).
  Also mine, no code: results in the master CV.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception).
- **Later (`docs/roadmap.md` §8):** the baseline profile (its own small design, any
  time) and 12's other leftovers (the title flying into the detail, shimmer); 13 the
  engineering notes.
- Deferred minors: the Logs of `docs/plan-android-step-20.md`, `docs/plan-android-step-21.md`
  (quick ones: a tap beside the growing shape reaches the Feed; `holdFor()` does nothing),
  `docs/plan-minors-17-19.md`, `docs/plan-filters-form.md` and `docs/plan-ci.md`;
  `convert_pay()` can round an exact half 10 Ft down (float); the cost message's 24 h
  credit window is off by an hour across a clock change, and a day with only non-credit
  failures says "$0.00" without naming them. The daily limit's: one request can overshoot
  it (checked before each); a refused added-job read says "Couldn't read the ad" and a
  refused filters draft says nothing (both as for the monthly cap); a refused mirror needs
  Retry by hand; no check on a negative env limit or `inf`; `account list` reads the
  limit twice.

## 2026-11-17 — Hungarian and English (server only, schema 20)

- Part 0 of the iPhone design passed first: the Asus shared (machine sharing) with a
  second phone on its own tailnet (GitHub login); `Tailscale-User-Login` arrives for a
  shared-in user and opens its account (`tester`, empty, kept for testing).
- Server `cf9a98c` (`feat/languages`, `docs/plan-languages.md`): migration 0020
  (`profiles.language`, `hu` | `en`, existing accounts `en`); `web/strings/hu.toml` with
  `en.toml`'s keys and placeholders (tests); the login middleware sets the request's
  language (a `ContextVar` in `web/strings.py`), so pages, `#jf-strings` and the API's
  labels follow the account; Me → Language (reloads on save); `/api/settings` `language`;
  the "Not allowed" refusal and `offline.html` in both, Hungarian first (`sw.js`
  `offline-v3`); manifest `short_name` "Job Finder"; "540e"/"$5,00" in Hungarian;
  `job-finder account add --language` (default `hu`), `account list` shows it.
- Final review (fresh reviewer): no Critical; fixed salary ends ("legalább/legfeljebb
  {amount}", "-tól" had the wrong vowel) and "A(z) Magyar …" in the CV mirror texts.
- Deployed on the Asus 2026-11-17 ~02:10: maintenance window, backup
  `job-finder-2026-11-17.db` (schema 19; this morning's schema-18 one kept as
  `schema18-job-finder-2026-11-17.db`). Checked on the second phone in Hungarian and on
  mine in English. Rollback `224463b` with that backup.
- Deferred minors: "Why this score" reasons (built in `rank/ranker.py`) stay English;
  requirement language names come from the AI facts ("English", "German"); the
  two-accounts test is sequential, not concurrent; `add_account()` defaults to `en` while
  the CLI defaults to `hu`; Hungarian "$5,00" (often written "5,00 $").

## 2026-11-17 — A daily AI limit per account (server only, schema 19)

- Design for testers on iPhone approved
  (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`): the web app catches up
  with Android instead of staying the prototype (replaces roadmap §8 item 14's "no
  catching up"); a native iOS app parked (no Mac; Compose Multiplatform + $99/yr +
  TestFlight if ever).
- Server `224463b` (`feat/daily-limit`, `docs/plan-daily-limit.md`): migration 0019
  (`ai_calls.profile_id`, `profiles.daily_limit_usd`); the worker refuses an account's AI
  work past its limit for the local day (`cv.error.daily_limit`, after the monthly cap);
  `job-finder account limit NAME USD|--default`; `account list` shows limit and today.
- Deployed on the Asus 2026-11-17: maintenance window, backup
  `job-finder-2026-11-17.db` (schema 18), 1911 tests pass there, `default` set to $5 a
  day. Rollback `90b8bdf` with that backup.

## 2026-11-17 — Where we were after the CV link minors (from CLAUDE.md)

- **Live:** server `90b8bdf` (schema 18) on the Asus (rollback `25aa14e`, no migration, no
  backup needed). App `main` `4e8720e`, checked on the phone (rollback `1af40a1`).
  Details: the top of `docs/history.md`.
- **Done 2026-11-16:** small open items 11 (CV links need a site, `HTTPS://` strips for
  display, `cv-import-v4` puts a school's lone year in `end`, marked unsure) and 7
  (closed: no problem seen, I'll raise it if one shows). Before it, the AI cost tracker
  (`docs/plan-cost-tracker.md`).
- **To check:** the 07:00 cost message in Discord on 2026-11-17; top up the API credit.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
- **Next:** mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** 12's leftovers (the job's title flying into the detail,
  shimmer, a baseline profile: it would also fix a stutter on the first open after
  start-up); 13 the engineering notes; 14 testers on iPhone through the web app. The
  small open items are all done.
- Deferred minors: the Logs of `docs/plan-android-step-20.md`, `docs/plan-android-step-21.md`
  (quick ones: a tap beside the growing shape reaches the Feed; `holdFor()` does nothing),
  `docs/plan-minors-17-19.md`, `docs/plan-filters-form.md` and `docs/plan-ci.md`;
  `convert_pay()` can round an exact half 10 Ft down (float); the cost message's 24 h
  credit window is off by an hour across a clock change, and a day with only non-credit
  failures says "$0.00" without naming them.

## 2026-11-16 — The CV link minors, small open items 7 and 11 (server only)

- Server `90b8bdf` (`fix/cv-links`): `_web_url()` refuses `https:x.hu` (no `//` after the
  scheme), `https://` alone, `//x`, `/galeria` and a host without a dot; `display_url()`
  strips `https://`, `http://` and `www.` in any case; `cv-import-v4` puts a school's lone
  year in `end` and marks it unsure (`ongoing()` reads a start with no end as "still
  attends"). The 2 master CVs in the dev DB still load under the stricter rule.
- Item 7 (the 30-day "old ad" step) closed by the author: no problem seen.
- Deployed on the Asus 2026-11-16: no migration, 1891 tests pass there, web and worker
  restarted. Rollback `25aa14e`.

## 2026-11-16 — Where we were after the AI cost tracker (from CLAUDE.md)

- **Live:** server `25aa14e` (schema 18) on the Asus (rollback `53918e0` with the backup
  `job-finder-2026-11-16.db`, schema 17). App `main` `4e8720e`, checked on the phone
  (rollback `1af40a1`). Details: the top of `docs/history.md`.
- **Done 2026-11-16:** the AI cost tracker and the log fix (`docs/plan-cost-tracker.md`):
  Anthropic's error text in the log and in `ai_calls.error`, `job-finder usage` per
  purpose and `--csv`, a morning Discord cost message in its own channel. Before it, the
  motion pass (roadmap §8 item 12, `docs/plan-android-step-20.md`, `-21.md`).
- **To check:** the 07:00 cost message in Discord on 2026-11-17; top up the API credit.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
- **Next:** mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** 12's leftovers (the job's title flying into the detail,
  shimmer, a baseline profile: it would also fix a stutter on the first open after
  start-up); 13 the engineering notes; 14 testers on iPhone through the web app. Small
  open items there too (§ "Small open items" 7, 11).
- Deferred minors: the Logs of `docs/plan-android-step-20.md`, `docs/plan-android-step-21.md`
  (quick ones: a tap beside the growing shape reaches the Feed; `holdFor()` does nothing),
  `docs/plan-minors-17-19.md`, `docs/plan-filters-form.md` and `docs/plan-ci.md`;
  `convert_pay()` can round an exact half 10 Ft down (float); the cost message's 24 h
  credit window is off by an hour across a clock change, and a day with only non-credit
  failures says "$0.00" without naming them.

## 2026-11-16 — The AI cost tracker and the log fix (server only)

- Why: CVs failed with `cv.error.ai_down` (HTTP 400, most likely the API credit ran out)
  and the log dropped Anthropic's message. Today's spend was ≈ $0.50 (the extract-v6
  re-read of 200 ads + 4 CVs), so the balance was already low.
- Server `25aa14e` (`feat/cost-tracker`, `docs/plan-cost-tracker.md`): `unavailable_from()`
  keeps Anthropic's message (`HTTP 400: …`, 200 chars) and marks credit errors (fatal in
  enrich); migration 0018 `ai_calls.error`; the worker now logs its failed calls;
  `job-finder usage` per purpose with a failed count, `--csv` for a spreadsheet;
  `costs.py` and the morning Discord message after `collect` (yesterday by ads / CVs /
  other, the month with CV work against the cap, a credit warning), sent to
  `DISCORD_COST_WEBHOOK_URL` (else `DISCORD_WEBHOOK_URL`); its errors never fail a run.
  Prices checked against Anthropic's list: unchanged. Final review (Opus): no critical or
  important findings.
- Deferred minors: the 24 h credit window is off by an hour across a clock change; a day
  with only non-credit failures says "$0.00" without naming them.
- Deployed on the Asus 2026-11-16 in a window: backup `job-finder-2026-11-16.db` with the
  old code (it replaced the morning's file of the same name), `init` to schema 18, 1881
  tests pass there, `usage` checked. Rollback `53918e0` plus that backup.

## 2026-11-16 — The motion pass, part B (app only)

- App `4e8720e` (`feat/grow-open`, `docs/plan-android-step-21.md`): Saved and Me grow solid
  out of their icon over the Feed (a growing rounded clip with a soft shadow, no fade),
  and Back or the back gesture shrinks them into it; every other screen keeps the slide
  (`motionFor()`, written by Claude at the author's request). Tuned on the phone: 450 ms,
  a gentle start that speeds up hard at the end. No server change. Rollback `1af40a1`.
- Deferred minors: the Log of the plan. A stutter on the very first open after start-up
  (debug build, first-time work); a baseline profile is the fix if it shows in release.

## 2026-11-16 — The motion pass, part A (app only)

- App `1af40a1` (`feat/motion`, `docs/plan-android-step-20.md`): the card behind grows to
  full size as the top card is dragged (`nextCardProgress()`); a tick when a drag crosses
  the swipe line (`crossedThreshold()`, written by Claude at the author's request) and a
  confirm tick on every fly-out; `animateItem()` on the Feed's List and on Saved. The
  final review's fix: each drag step runs inside the launch, so steps queued in one frame
  are not lost. Filters left the Feed's top bar (the author: it lives on Me; the empty
  Feed's Check filters stays). Checked on the phone before the Filters change (rollback
  `074373d`). No server change.
- Deferred minors: a row fading out of List/Saved can still be tapped for a moment;
  after Undo the old top card drops from full size to 0.95 in one frame.
- Part B chosen with a preview: Saved and Me open by growing solid out of their icon
  (no fade, rounded corners, a soft shadow on the edge), plus predictive back.

## 2026-11-16 — Pay per hour, week, month or year

- Server `c42e9e6` (`feat/pay-period`, `docs/plan-pay-period.md`, design
  `docs/superpowers/specs/2026-11-15-pay-period-settings-design.md`): the `weekly_hours`
  fact (`extract-v6`: daily hours × 5, a range's lower end, null for flexible hours and
  shift patterns); `job_finder/pay.py` (`weekly_hours_of()`, `convert_pay()`); migration
  0017 `profiles.pay_period` (default month); `GET`/`POST /api/settings` (only the fields
  sent change); `salary_view()` in the chosen period, "≈" and the ad's own figure under
  it; the card's hours tag ("Part-time · 20 h/wk"); Me → Pay on the web. The final
  review's fixes: saves in tap order with the last tap winning (web and phone), a quiet
  Feed refresh restarts a running load.
- Server `53918e0` (`fix/pay-hours`, the author after trying Hour on the phone): an ad
  that doesn't say part time counts 40 h/week; before, Hour left ATS jobs (no employment
  items) monthly.
- Deployed on the Asus 2026-11-16 in a window: backup `job-finder-2026-11-16.db` with the
  old code, `init` to schema 17, `enrich --limit 200` (200 re-read, 0 failed). The new
  checks in `local/fact_checks.py` (#580 30 h, #386 and #388 20 h) pass there; the old
  ones wait for their ads to be re-read. The check file now takes the database path.
  Rollback `e2bf7e9` plus that backup.
- App `e2f9332` (`feat/pay-period`): Me's Notifications item became Settings (the two
  switches and Pay), `PayViewModel` (kept by the Activity so Back doesn't cancel a save),
  `FeedViewModel.refresh(quiet = true)`. App `074373d`: the note under Pay. Checked on
  the phone (rollback `1023a62`).

## 2026-11-15 — "Marked applied" checked end to end

- A real profession.hu application: its confirmation email marked the liked job applied,
  the phone showed one "Marked applied" notification, and a tap opened Saved. The last
  open check of `docs/plan-android-step-17.md`.

## 2026-11-15 — The picker's Recent view

- App `1023a62` (`feat/picker-recents`): the picker's root sets `FLAG_SUPPORTS_RECENTS`
  and `FLAG_LOCAL_ONLY` (the picker asks only local roots for recent files);
  `queryRecentDocuments()` gives `recentFiles()` (dated CVs only, newest first, at most
  10). Checked on the phone (rollback `c695f8f`). Small open item 10 done.

## 2026-11-15 — The CV picker: names and the profession.hu upload

- Server `4b5f01a` (`feat/picker-cv`): `pdf_filename()` is "<job title> - <company>.pdf",
  each part cut to 40 characters at a word (`shorten()`); saved rows send `pdf_size`.
  Server `e2bf7e9` (`fix/picker-date`): saved rows send `approved_at`. Deployed on the
  Asus 2026-11-15 (no migration; rollback `be15b9d`).
- App `bc68b48`, `212afce`: the picker row carries the size and the approval time.
  App `c695f8f` (`fix/picker-upload`): each open's copy gets its own temp file, dated
  with the approval time. The cause was Chrome's `ERR_UPLOAD_FILE_CHANGED`, found by
  watching the tab over USB (DevTools protocol); size and date alone did not fix it.
  Installed on the phone, upload checked on profession.hu (rollback `90e542e`).
- Checked: "New jobs are in" comes after 8:00 without opening the app.

## 2026-11-15 — The minors of steps 17 and 19 deployed

- Server `be15b9d` (merge of `feat/minors`, `5e7ed94`): migration 16, two triggers refuse
  `applied_by` without `applied_at` (a CHECK would need a table rebuild whose `DROP TABLE`
  cascades); the migration runner keeps a trigger's `BEGIN … END` whole. Deployed on the
  Asus 2026-11-15 (0 rows to clean; backup `job-finder-2026-11-15.db` 15:39 before it;
  1797 tests passed there). Rollback: `f68bb47` **with that backup restored**.
- App `90e542e` (merge of `feat/minors-2`): remember first, then post; after a day or more
  without the permission the first CV/applied look only remembers (`quietCatchUp()`); a
  pull during a quiet Saved load shows its spinner and its own answer. Checked on the
  phone. Rollback `8bc9523`.
- Plan + Log: `docs/plan-minors-17-19.md`.

## 2026-11-15 — Where we were after the second README screenshot (from CLAUDE.md)

- **Live:** server `f68bb47` (schema 15) on the Asus (rollback `7076896`). App `main`
  `88ef6e3` (step 19), checked on the phone (rollback `91e62d0`). Since then only docs
  (`f368c3f`) and an app preview change (`8bc9523`), nothing to deploy. Details: the top
  of `docs/history.md`.
- **Done 2026-11-15:** the README's second screenshot (Saved + Filters,
  `docs/img/phone-saved-filters.png`, from the app's previews; Filters' sample places
  are now Budapest, Pest megye).
- **To check (from 2026-11-14, result not written down yet):** after 8:00, "New jobs are
  in" comes **without opening the app**. If it fails: phone on the cable, `adb shell
  dumpsys usagestats` (NOTIFICATION_INTERRUPTION) and `dumpsys jobscheduler
  io.github.tardosakan.jobfinder` (unsatisfied CONNECTIVITY).
- **Still open:** the "Marked applied" end-to-end test waits for a real profession.hu
  application.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
- **Next:** step 19's three deferred minors (its Log); step 17's minor 5 (a server CHECK
  for `applied_by`/`applied_at`). Mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** 12 the motion pass (Android); 13 the engineering
  notes; 14 testers on iPhone through the web app. Small open items there too (§ "Small
  open items" 7, 8, 10, 11).
- Deferred minors: the Logs of `docs/plan-android-step-19.md`, `docs/plan-filters-form.md`
  and `docs/plan-ci.md`.

## 2026-11-14 — Where we were after planning roadmap items 12–14 (from CLAUDE.md)

- **Live:** server `f68bb47` (schema 15) on the Asus (rollback `7076896`). App `main`
  `88ef6e3` (step 19), checked on the phone (rollback `91e62d0`). Details: the top of
  `docs/history.md`.
- **To check (2026-11-14):** after 8:00, "New jobs are in" comes **without opening the
  app**. If it fails: phone on the cable, `adb shell dumpsys usagestats`
  (NOTIFICATION_INTERRUPTION) and `dumpsys jobscheduler io.github.tardosakan.jobfinder`
  (unsatisfied CONNECTIVITY).
- **Still open:** the "Marked applied" end-to-end test waits for a real profession.hu
  application.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
- **Next:** a second README screenshot; step 19's three deferred minors (its Log); step
  17's minor 5 (a server CHECK for `applied_by`/`applied_at`). Mine, no code: results in
  the master CV.
- **Later (planned 2026-11-14, `docs/roadmap.md` §8):** 12 the motion pass (Android); 13
  the engineering notes (small security/ops adds + a README section); 14 testers on
  iPhone through the web app. The web app stays the prototype; a real iPhone app, if
  ever, is a proper iOS app (no Mac now).
- Deferred minors: the Logs of `docs/plan-android-step-19.md`, `docs/plan-filters-form.md`
  and `docs/plan-ci.md`.

## 2026-11-14 — Where we were after Android step 19 (from CLAUDE.md)

- **Live:** server `f68bb47` (schema 15) on the Asus since 2026-11-14 (rollback
  `7076896`). App `main` `88ef6e3`: step 19, the deferred minors of steps 16–18 (one
  notification at a time, none while the app is open, own icons, Paste text only, Saved's
  reload and dialogs). Checked on the phone. Rollback: app `91e62d0`. Details: the top of
  `docs/history.md`; plan + Log `docs/plan-android-step-19.md`.
- **To check today (2026-11-14):** after 8:00, "New jobs are in" comes **without opening
  the app**. If it fails again: phone on the cable, read `adb shell dumpsys usagestats`
  (NOTIFICATION_INTERRUPTION times) and `dumpsys jobscheduler io.github.tardosakan.jobfinder`
  (unsatisfied CONNECTIVITY).
- **Still open:** the "Marked applied" end-to-end test waits for a real profession.hu
  application.
- **On hold until I ask:** more notifications (roadmap §8 item 10) and more sources
  (item 11).
- **Next:** a second README screenshot; step 19's three deferred minors (its Log). Later: the motion pass, the engineering notes, testers on iPhone (`docs/roadmap.md` §8 items 12–14). The
  Android portfolio editor already works (checked 2026-11-14). Mine, no code: results in
  the master CV.
- Priority order and small open items: `docs/roadmap.md` §8; deferred minors: the Logs of
  `docs/plan-android-step-19.md`, `docs/plan-filters-form.md` and `docs/plan-ci.md`.

## 2026-11-14 — Android step 19: the deferred minors of steps 16–18

- App `main` `88ef6e3` (merge of `feat/minors`), installed and checked on the phone.
  Rollback: app `91e62d0`. No server change. Morning notification: one at a time (a
  `Mutex`), none while the app is open, the day kept without the permission, its own icon
  (Feed cards). "Marked applied": no wait for `/api/cv`, one at a time, no news lost
  without the permission, a check icon. Store errors get their own log line. Add form: a
  cancelled save is no fault, Paste takes text only. Saved: a reload asked during a load
  comes after it; Edit/Remove dialogs survive turning the phone. Plan + Log:
  `docs/plan-android-step-19.md`.

## 2026-11-14 — Add-job deferred minors fixed and deployed

- `f68bb47` on the Asus (web + worker restarted, no migration, schema 15). Rollback:
  `7076896`. The six deferred minors from `docs/plan-add-job.md`'s Log: the over-cap
  title, removal mid-read as a cancel, Try again keeps ok facts, no second call when the
  AI is down, Undo counts swipes and added jobs apart, no textarea `maxlength`. Checked:
  the add form opens on the phone. Server-side, so the app gets fixes 1–5 as well.

## 2026-11-13 — Where we were after adding a job by hand (from CLAUDE.md)

- **Live on the Asus:** `7076896` (schema 15): Saved → "Add a job" — paste a whole ad
  (and a link); the worker reads its title, company and facts, and "Make CV" works as for
  any saved job. Checked on the phone (browser). Rollback: server `1bdc5b8` and the
  pre-migration backup `/srv/job-finder-backups/job-finder-2026-11-13.db` (19:24). App
  `b1e07fd` unchanged. Details: the top of `docs/history.md`; plan + Log (rulings,
  deferred minors) `docs/plan-add-job.md`.
- **To check on 2026-11-14:** after 8:00, "New jobs are in" comes **without opening the
  app**. If it fails again: phone on the cable, read `adb shell dumpsys usagestats`
  (NOTIFICATION_INTERRUPTION times) and `dumpsys jobscheduler io.github.tardosakan.jobfinder`
  (unsatisfied CONNECTIVITY).
- **Still open:** the "Marked applied" end-to-end test waits for a real profession.hu
  application.
- **On hold until I ask:** more notifications (roadmap §8 item 10) and more sources
  (item 11).
- **Next:** Android step 18, adding a job in the app (write
  `docs/plan-android-step-18.md`: the add form, the reading state, Edit/Remove/Try again,
  over the existing `/api/added` routes); then the Android portfolio editor (item 8), the
  notification deferred minors (steps 16/17), a second README screenshot. Mine, no code:
  results in the master CV.
- Priority order and small open items: `docs/roadmap.md` §8; deferred minors: the Logs of
  `docs/plan-add-job.md`, `docs/plan-android-step-17.md`, `docs/plan-android-step-16.md`,
  `docs/plan-filters-form.md` and `docs/plan-ci.md`.

## 2026-11-13 — Android step 18: add a job in the app

- **Built:** Saved's top bar has a filled **"＋ Add job"** button where the Me icon was
  (Filters lost its Me icon too; Me stays on the Feed). It opens the Add form: a big paste
  box, Paste (reads the clipboard only when tapped), the count or "too short for a CV"
  (`pasteHint()`), an optional link; Save waits for the server, then Saved loads again.
  An added row: an "Added" tag, "Reading the ad…" (polled), "Couldn't read the ad" + Try
  again, and a ⋮ menu with Edit (title, company) and Remove (asks first; not once
  applied). A tap on an added row opens its detail without the swipe bar; "Open ad" only
  with a link. No server change.
- **Design** `docs/superpowers/specs/2026-11-13-android-add-job-design.md` (the author
  picked the ⋮ menu on the row, A, and the filled pill out of four mockups); **plan + Log**
  (rulings, final review, deferred minors) `docs/plan-android-step-18.md`.
- **App:** `main` `91e62d0` (was `b1e07fd`, the rollback). Server unchanged (`7076896`).
  Checked on the phone 2026-11-13.

## 2026-11-13 — Where we were before adding a job by hand (from CLAUDE.md)

- **Live on the Asus:** `main` `1b60fa4` (schema 14), unchanged. App `b1e07fd`: the
  Morning and Applied switches moved from Me to a Notifications screen (a bell item on
  Me); checked on the phone. Rollback: server `79b579b` and the pre-migration backup
  `/srv/job-finder-backups/job-finder-2026-11-12.db`, app `6de4cb1`. Details: the top of
  `docs/history.md`.
- **To check on 2026-11-14:** after 8:00, "New jobs are in" comes **without opening the
  app**. On 11-13 it came only at 19:30: the 15-minute looks never ran from 00:44, the
  phone blocking the app's background network (`APP_BACKGROUND` plus a Samsung block;
  battery was already Unrestricted). If it fails again: phone on the cable, read
  `adb shell dumpsys usagestats` (NOTIFICATION_INTERRUPTION times) and
  `dumpsys jobscheduler io.github.tardosakan.jobfinder` (unsatisfied CONNECTIVITY).
- **Still open:** the "Marked applied" end-to-end test waits for a real profession.hu
  application (a confirmation forwarded by hand is skipped: sender and DKIM change).
- **On hold until I ask:** more notifications (roadmap §8 item 10) and more sources
  (item 11).
- **Next:** pick from `docs/roadmap.md` §8: add a job by hand (item 3, design approved), the Android portfolio
  editor (item 8), the notification deferred minors (steps 16/17), the README (a second
  screenshot). Mine, no code: results in the master CV. Design pass and photo are done.
- Priority order and small open items: `docs/roadmap.md` §8; deferred minors: the Logs of
  `docs/plan-android-step-17.md`, `docs/plan-android-step-16.md`,
  `docs/plan-filters-form.md` and `docs/plan-ci.md`.

## 2026-11-13 — Add a job by hand deployed (server + web, schema 15)

- **Why:** share-to-app was dropped (a shared link can't be read reliably: LinkedIn needs
  a login); the only reason to bring an outside job in is a tailored CV. Design
  `docs/superpowers/specs/2026-11-13-add-job-by-hand-design.md`, plan + Log (rulings,
  deferred minors) `docs/plan-add-job.md`.
- **Built:** Saved → "Add a job" (`/saved/add`): paste the whole ad and an optional link;
  it is saved as a like at once, the worker reads its title and company (a new small
  Haiku call) and its facts, and "Make CV" works as for any saved job. Edit (title,
  company), Remove (not once applied), Try again. Pasted jobs are owned by one account
  and never reach a feed, dedup or the collector. `fallback_title()` written by Claude at
  the author's request. Final review (fresh reviewer): 0 Critical, 2 Important (swipe
  reports and `swipes --clear` counted or deleted added jobs; Try again never re-read a
  fallback title), both fixed.
- **Deployed** `7076896` at ~19:30: timers, web and worker stopped; backup with the old
  code → `/srv/job-finder-backups/job-finder-2026-11-13.db` (19:24, schema 14);
  `git pull`, `uv sync --frozen`, 1786 tests passed on the Asus, `init` → schema 15; all
  four units active. Checked on the phone (browser): a real ad pasted, title and company
  read right.
- **Rollback target:** server `1bdc5b8` plus `/srv/job-finder-backups/job-finder-2026-11-13.db`
  (taken 19:24, before the migration).
- **Next here:** the Android screens (`docs/plan-android-step-18.md`, not written yet).

## 2026-11-13 — Notifications on its own screen (app only)

- **Built and installed:** app `b1e07fd`. Me's Notifications card became a bell item
  ("Notifications", "Morning and Applied") after Photo; it opens a Notifications screen
  with the same two On | Off switches (`ui/me/NotificationsScreen.kt`, `NotificationsKey`
  on top of Me). No server change. Checked on the phone by the author.
- **Decided (the author):** no more notifications and no more sources until the author
  asks (roadmap §8 items 10, 11).

## 2026-11-13 — Where we were when the marked-applied notification was deployed (from CLAUDE.md)

- **Live on the Asus:** `main` `1b60fa4` (the marked-applied notification; schema 14);
  app `6de4cb1`. Rollback: server `79b579b` and the pre-migration backup
  `/srv/job-finder-backups/job-finder-2026-11-12.db`, app `a728b84`. Details: the top of
  `docs/history.md`.
- **To check on 2026-11-14:** after 8:00, "New jobs are in" comes **without opening the
  app**. On 11-13 it came only at 19:30: the 15-minute looks never ran from 00:44, the
  phone blocking the app's background network (`APP_BACKGROUND` plus a Samsung block;
  battery was already Unrestricted). If it fails again: phone on the cable, read
  `adb shell dumpsys usagestats` (NOTIFICATION_INTERRUPTION times) and
  `dumpsys jobscheduler io.github.tardosakan.jobfinder` (unsatisfied CONNECTIVITY).
- **Still open:** the "Marked applied" end-to-end test waits for a real profession.hu
  application (a confirmation forwarded by hand is skipped: sender and DKIM change).
- **Next:** pick from `docs/roadmap.md` §8 (item 10's other notifications, item 11). The
  README still lacks made-up names in the alert fixtures and a second screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; deferred minors: the Logs of
  `docs/plan-android-step-17.md`, `docs/plan-android-step-16.md`,
  `docs/plan-filters-form.md` and `docs/plan-ci.md`.

## 2026-11-13 — Where we were when the morning notification was deployed (from CLAUDE.md)

- **Live on the Asus:** `main` `79b579b` (the morning notification; schema 13, no
  migration); app `a728b84`. Rollback: server `8bf2639` (restart web), app `456ffc5`; no DB
  restore. Details: the top of `docs/history.md`.
- **To check on 2026-11-13:** after 8:00, one "New jobs are in" notification, a tap opens
  the Feed; none after that. Also the morning run's skipped count (`job-finder runs
  --limit 2`) looks like the day before (the card check counts only confirmed accounts).
- **Next:** the "marked applied" notification (roadmap §8 item 10). The README is
  caught up; still open there: made-up names in the alert fixtures, a second screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; deferred minors: the Logs of
  `docs/plan-android-step-16.md`, `docs/plan-filters-form.md` and `docs/plan-ci.md`.

## 2026-11-13 — The "marked applied" notification, deployed

- **Built** (`docs/plan-android-step-17.md`): when a confirmation email marks a liked job
  applied, the app says "Marked applied" ("<title> at <company>"); a tap opens Saved.
  The server remembers who marked it (`decisions.applied_by`: `email` | `hand`,
  migration 14) and `/api/saved` sends `applied_by` and `company`. The app's
  `appliedNews()` (written by Claude at the author's request) announces email marks not
  seen before; the first look only remembers. Its own Me switch and "Applied jobs"
  channel.
- **Deployed:** server `1b60fa4` (schema 14; pulled and migrated 2026-11-12, web and
  worker restarted 2026-11-13, `/api/saved` checked), app `6de4cb1` installed, switch On.
- **Not yet tested end to end:** a hand-forwarded confirmation is skipped (sender and
  DKIM are no longer profession.hu's); the next real application through the Gmail
  filter is the test.
- **Rollback:** server `79b579b` (refuses schema 14) with the pre-migration backup
  `/srv/job-finder-backups/job-finder-2026-11-12.db` (restore it, restart web and
  worker), app `a728b84`.
- Deferred minors: the plan's Log.

## 2026-11-12 — Where we were when the filters form was deployed (from CLAUDE.md)

- **Live on the Asus:** `main` `8bf2639` (Filters as a form, schema 13); app `456ffc5`.
  Rollback (the old code refuses schema 13): restore
  `/srv/job-finder-backups/job-finder-2026-11-12.db`, server `0b7e9b3`, app `13bde46`.
  Steps and details: the top of `docs/history.md`.
- **To check on 2026-11-13:** the morning run's skipped count (`job-finder runs --limit 2`)
  looks like the day before (the card check now counts only confirmed accounts).
- **Next:** the README (roadmap §8 item 1, catch-up list there). Then notifications.
- Priority order and small open items: `docs/roadmap.md` §8; deferred minors: the
  `docs/plan-filters-form.md` and `docs/plan-ci.md` Logs.

## 2026-11-12 — The morning notification, deployed

- **Built** (`docs/plan-android-step-16.md`, spec
  `docs/superpowers/specs/2026-11-12-morning-notification-design.md`): after 8:00 on a
  morning whose run delivered new jobs (ok or warning, new > 0, started today), the app
  says "New jobs are in" once; a tap opens the Feed and reloads it. `/api/status` sends the
  run's `started` (ISO with offset). The app's `MorningWatcher` looks every 15 minutes
  (WorkManager), `shouldAnnounce()` decides (written by Claude at the author's request),
  `MorningStore` remembers the day; a Morning notification On | Off switch on Me, its own
  "Morning jobs" channel.
- **Deployed:** server `79b579b` (no migration, schema 13; web restarted, `started` checked),
  app `a728b84` installed; the first notification came on opening the app.
- **Rollback:** server `8bf2639` (restart web), app `456ffc5`. No DB restore.
- Deferred minors: the plan's Log.

## 2026-11-12 — Where we were when the filters form server side was done (from CLAUDE.md)

- **Live on the Asus:** unchanged, `0b7e9b3` (sort by distance); app `13bde46`. Rollback
  target: server `6231c8b`, app `0af7634`. Rule #15 "developer role" is disabled there
  (job types decide); delete its block from the Asus `my-preferences.toml`, never re-import.
- **Filters as a form** (`docs/plan-filters-form.md`, spec
  `docs/superpowers/specs/2026-11-12-filters-form-design.md`): Tasks 1–6 done, reviewed and
  pushed on `feat/filters-form` (`d10bced`, not merged; schema 13). **Next: Task 7**
  (Android app, in `job-finder-android`; `POST /api/filters/confirm` needs `{}` as JSON),
  then **Task 8** (deploy: migrate, `filters convert` dry run then `--write` on my account
  before the new app; the app's save is refused until converted). Then merge to `main`.
  Rulings and deferred minors: the plan's Log; ledger
  `.superpowers/sdd/plan-filters-form/progress.md` (delete after Task 8).
- **Pushed back:** the README (roadmap §8 item 1, catch-up list there). Then notifications.
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-12 — Filters as a form, deployed

- **Built** (`docs/plan-filters-form.md`, spec
  `docs/superpowers/specs/2026-11-12-filters-form-design.md`): every account sets its
  filters as one five-section form in the app (Where, Job types, My level, Languages I
  speak, Hide titles with), stored as preferences rows (schema 13). The CV worker fills in
  an empty form after the first approved CV (`filled`, "Looks right" → `confirmed`); only
  confirmed accounts count for the card check. Skills and education come live from the
  approved CV. `prefs import/enable/disable` are refused for an account with a form;
  `job-finder filters convert` turns hand-imported rules into the form once.
- **Deployed:** server `feat/filters-form` `934f1fc` (merged to `main` after),
  `filters convert --write` on the author's account (Budapest town + county, Pest county,
  remote; 8 job types; Entry, up to 3 years; hungarian, english; 13 title words; dropped:
  the AI student-job rule, hand-written skills and education). `ranked` looked as
  expected. App `456ffc5` installed from Android Studio.
- **Rollback:** the old code refuses schema 13, so: stop the timers, web and worker,
  restore `/srv/job-finder-backups/job-finder-2026-11-12.db` (taken with the old code just
  before), `git checkout 0b7e9b3`, `uv sync --frozen`, start again; app `13bde46`.
- **Open:** the next morning run's skipped count to check; the Asus moves back to `main`
  (`git switch main && git pull`). Deferred minors: the plan's Log.

## 2026-11-12 — Where we were when the filters form started (from CLAUDE.md)

- **Live on the Asus:** unchanged, `0b7e9b3` (sort by distance); app `13bde46`. Rollback
  target: server `6231c8b`, app `0af7634`. Rule #15 "developer role" is disabled there
  (job types decide); delete its block from the Asus `my-preferences.toml`, never re-import.
- **In progress: Filters as a form** each person sets in the app (Where, Job types, My
  level, Languages, Hide titles), filled in from the approved CV. Spec
  `docs/superpowers/specs/2026-11-12-filters-form-design.md`, plan `docs/plan-filters-form.md`,
  branch `feat/filters-form` (pushed). Subagent-driven; Task 1 done (`30c250c`); ledger
  `.superpowers/sdd/plan-filters-form/progress.md`: **resume at Task 2**. Claude writes
  `cv_level()` too (the author asked). Tasks 7 (Android) and 8 (deploy) are done together.
- **Pushed back:** the README (roadmap §8 item 1, catch-up list there). Then notifications.
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-12 — Where we were after sort by distance (from CLAUDE.md)

- **Everything is on the Asus**: pulled to `0b7e9b3` (2026-11-12), web restarted, no
  schema change; app `13bde46` on the phone. Rollback target: server `6231c8b`, app
  `0af7634`.
- **Sort by distance done** (`docs/plan-distance-sort.md`): straight-line km from the
  approved CV's town (`geo.py`, KSH + GeoNames town table); a coloured km circle in front
  of every List row (near < 20, mid ≤ 60, far; remote a house) on web and app, which
  replaces the score on the web List; a Distance sort. Checked on the phone 2026-11-12.
  Deferred minors: the plan's Log.
- **The author's master CV:** change the English title "Technical Technician" (e.g.
  Field Service Technician) and check the Hungarian one after the mirror; results per
  job would help most. Android editor for the portfolio: later (web first).
- **Next:** notifications (roadmap §8 priority item 10), the 8a step 3 check. Previous
  note: `docs/history.md`, 2026-11-12 (after the step 15 phone check).
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-12 — Sort by distance

Plan `docs/plan-distance-sort.md`, spec
`docs/superpowers/specs/2026-11-12-distance-sort-design.md`. Server `6231c8b..0b7e9b3`
(deployed, web restarted, no migration), app `8e6f524`, `13bde46`. Rollback: server
`6231c8b`, app `0af7634`.

- Home is the approved master CV's town (HU first, then EN); a draft doesn't count.
  `geo.py` reads it (postcode, "H-2040", district, ", county") and finds job towns
  ignoring accents; Komló/Kömlő-style clashes need the county.
- Town table `data/hu_towns.csv`: KSH 2025 names and counties, GeoNames coordinates
  (GeoNames alone mixed in farmsteads); Budapest is one row; 11 tiny villages have no
  coordinates.
- Haversine km, nearest town for multi-town ads, none for remote. Computed per request,
  never stored. `nearest_km()` written by Claude at the author's request.
- After the phone check the author picked a round km circle coloured by distance
  (mockups C1–C6); it replaces the score on the web List, and the km left the grey line.
- Final review (opus): no blockers; three minors fixed (postcode spellings, the no-home
  note, km in `/api/jobs`), four deferred (the plan's Log).

## 2026-11-12 — Where we were after the step 15 phone check (from CLAUDE.md)

- **Everything is on the Asus**: pulled to `e50ecbc` (2026-11-11), web and worker
  running; since then only docs. Rollback target for the CV work: `94c34ba`.
- **Step 15 done** (`docs/plan-android-step-15.md`): the CV in one language with the
  EN | HU switch, edits mirrored to the other language; checked on the phone 2026-11-12.
  Open: the mirror translates too word for word (it sees only the changed lines; Log).
- **The author's master CV:** change the English title "Technical Technician" (e.g.
  Field Service Technician) and check the Hungarian one after the mirror; results per
  job would help most. Android editor for the portfolio: later (web first).
- **Next:** sort by distance (roadmap §8 priority item 9), notifications (priority item
  10), the 8a step 3 check. Previous note: `docs/history.md`, 2026-11-11 (after the CV
  rules and portfolio).
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-11 — Where we were after the CV rules and portfolio (from CLAUDE.md)

- **Everything is on the Asus** (2026-11-11): pulled to `e50ecbc`, web and worker
  restarted. No schema change. Rollback target for the CV work: `94c34ba`.
- **CV work live** (`docs/plan-cv-portfolio.md`, spec
  `docs/superpowers/specs/2026-11-11-cv-rules-and-links-design.md`): a "Portfólió és
  linkek" section (the AI picks items, code copies links), project links, school
  "– jelenleg", languages in columns; summary rules without samples
  (`cv-tailor-v12`); Opus writes the tailored CVs; the goal line is never a new claim;
  a root said twice ("Technical Technician") gets a yellow mark. History: 2026-11-11.
- **The author's master CV:** change the English title "Technical Technician" (e.g.
  Field Service Technician) and check the Hungarian one after the mirror; results per
  job would help most. Android editor for the portfolio: later (web first).
- **Next:** step 15's phone check and docs (Task 8 of `docs/plan-android-step-15.md`),
  sort by distance (roadmap §8 priority item 9), notifications (priority item 10), the
  8a step 3 check. Previous note: `docs/history.md`, 2026-11-11 (after the CV file name).
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-12 — Android step 15 checked on the phone

Plan `docs/plan-android-step-15.md`, spec
`docs/superpowers/specs/2026-10-30-cv-one-language-design.md`. Deployed 2026-10-31
(server `1169606`, app `f098c66`, schema 12); rollback: server `bfea359` with the DB
backup `job-finder-2026-10-30.db` (schema 11).

- The app's master CV shows one language with an EN | HU switch, fold-out sections, ✎ Edit
  per item on its own page, and + Add. An edit in one approved CV reaches the other:
  names, dates and levels at once, wording through a `cv_mirror` request the worker
  translates (Opus).
- Phone check 2026-11-12: switch, title edit (translated after "Hungarian updating…"),
  date (at once), add and remove a skill: all fine.
- Open: the mirror translates too word for word; it sees only the changed lines, without
  their item (plan Log). Deferred minors: the plan's Log.

## 2026-11-11 — Where we were after the CV file name (from CLAUDE.md)

- **Everything is on the Asus** (2026-11-11): pulled to `0b43b73`, 1519 passed, web and
  worker restarted. No schema change. Live: the feed lock (`0d4bb4a`), backups 600 and
  quiet closed pipe (`1003c15`), #146 place filter (`d03ce71`), and the CV file name.
- **CV file name** `<name> - CV - <company>.pdf` (server `eb205b2`, app `0af7634`): the
  name comes from the approved master CV; the picker shows it, with the job title as its
  summary. Checked on the phone. Wish for later: roadmap §8 small item 10 (CVs in the
  picker's Recent view).
- **The applied email was not a bug:** it is read only by the 07:00 collect; the user
  had marked the job by hand before that, so the match was skipped as already applied.
  The author keeps the daily check (no hourly inbox check).
- **CI** (`docs/plan-ci.md`): five checks, e2e and performance on every push; speed
  limits ranking 2 s, feed 2.5 s. Warning to clear some day: `actions/checkout@v4` and
  `astral-sh/setup-uv@v6` target the deprecated Node 20. The repo is still private.
- **Next:** step 15's phone check and docs (Task 8 of `docs/plan-android-step-15.md`).
  Then the master CV to-do (licence, English proof, goal, MATE, results per job), sort by
  distance (roadmap §8 priority item 9), notifications (priority item 10), the 8a step 3
  check.
  Previous note: `docs/history.md`, 2026-11-11 (after the feed slowdown fix).
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-11 — CV rules, portfolio and links, the summary fixes

Plan `docs/plan-cv-portfolio.md`, spec
`docs/superpowers/specs/2026-11-11-cv-rules-and-links-design.md`. Deployed in five pulls
the same day (`8695ddd`, `ae3abe2`, `de8a1b4`, `ed3e3ab`, `e50ecbc`); rollback target
`94c34ba` (what the Asus ran before). No schema change: the CV is JSON, old rows load
with an empty portfolio (`load_master`).

- **Portfolio & links:** `MasterCV.portfolio` (name, url, description), `Project.url`;
  the AI picks by index, code copies every link (`cv/links.py`: `href`, `display_url`).
  An item with no description counts only when its name alone fits the ad. The import
  sorts profile links (contact) from work links (portfolio) and mends a link the PDF
  broke. Android: no change (it ignores unknown keys); its editor for the section later.
- **Layout:** a school with a start and no end prints "– jelenleg" / "– present" and
  sorts first (`ongoing()`); languages in two columns, levels grey; date column 31 mm.
- **Summary rules, rules only** (the author: "nothing concrete in it, just rules"): three
  labelled lines kept; the goal is growth in the ad's industry, built from the
  experience and the ad, never from the old master goal (it named one career and
  "pályakezdő"). Fitting the ad matters, not new wording each time (the author: "you
  don't have to change it in every CV"); "felelősséget vállal" banned.
- **Opus writes the tailored CVs** (`TAILOR_MODEL`): Sonnet wrote "feladatokat vinni" and
  claimed an industry the person never worked in; Opus 4 of 4 right. Code ends every
  summary line with a full stop.
- **Checks:** the goal line is a wish, not a new claim ("Goal: to grow in DevOps" had
  blocked the approval); `doubled_word()` finds a root said twice ("Technical
  Technician", from a word-for-word translation of "Műszaki technikus"): a yellow mark on
  a tailored CV, a highlight on a translated draft; the translate and mirror prompts name
  titles as CVs do.
- **Versions:** `cv-tailor-v12`, `cv-import-v3`, `cv-translate-v4`, `cv-mirror-v3`.
- **Deferred minors** (final review): edge links (`https:x.hu`, `https://` with no host,
  `//x`, `HTTPS://` not stripped for display); a `cv-style.toml` whose section sets
  lack "portfolio" hides it (none on the Asus); `ongoing()` trusts the import to put a
  lone year in `end`.

## 2026-11-11 — Where we were after the feed slowdown fix (from CLAUDE.md)

- **Feed slowdown fixed and pushed** (`0d4bb4a`, CI green): Python's sqlite3 lets go of
  the GIL on every row, so feeds ranked in threads at once fought over it. The web app now
  ranks one feed at a time (a lock in `create_app`). Load test, 10,000 jobs: 4 phones
  13 s → 1.3 s; 20 phones all finish (10.6 s, a queue at about 1.3 feeds a second).
  Roadmap §8 small item 9.
- **Not on the Asus yet:** `0d4bb4a` (the lock), `1003c15` (backups 600, quiet closed
  pipe) and `d03ce71` (#146, place filter reads countries outside Europe). `git pull` +
  restart, no schema change.
- **Uncommitted in the main folder:** the CV file-name work (`web/app.py`,
  `web/tailored.py`, `tests/test_tailored_web.py`, also in the Android repo) and the
  step-15 deploy note. Open bug: the applied email doesn't mark the job applied.
- **CI** (`docs/plan-ci.md`): five checks, e2e and performance on every push; speed
  limits ranking 2 s, feed 2.5 s. Warning to clear some day: `actions/checkout@v4` and
  `astral-sh/setup-uv@v6` target the deprecated Node 20. The repo is still private.
- **Still open from before:** the master CV to-do (licence, English proof, goal, MATE,
  results per job), step 15's phone check and docs (Task 8 of
  `docs/plan-android-step-15.md`), then sort by distance (roadmap §8 item 9) and
  notifications (item 10); the 8a step 3 check. Previous note: `docs/history.md`,
  2026-11-11.
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-11 — Where we were after CI and the four kinds of tests (from CLAUDE.md)

- **CI is on `main`** (merge `248854a`, green): GitHub Actions runs the five checks, then
  the e2e (Playwright) and performance (benchmarks) jobs on Ubuntu 24.04 (pinned:
  `ubuntu-latest` = 26.04 broke Chromium's install). Speed limits from CI: ranking 2 s,
  feed 2.5 s. `load` is a default uv group (Locust). Plan + Log: `docs/plan-ci.md`.
  The repo is still private; making it public is the author's step for later.
- **Not on the Asus yet:** `1003c15` (backups 600, quiet closed pipe) and `d03ce71`
  (#146, place filter reads countries outside Europe). `git pull` + restart, no schema
  change. The CI merge changes no app code.
- **Uncommitted in the main folder:** the CV file-name work (`web/app.py`,
  `web/tailored.py`, `tests/test_tailored_web.py`, also in the Android repo) and the
  step-15 deploy note. Open bug: the applied email doesn't mark the job applied.
- **Found by the load test:** feed requests at the same time slow each other down
  (roadmap §8 small item 9; start at `ranked_jobs()` in `rank/feed.py`).
- **Still open from before:** the master CV to-do (licence, English proof, goal, MATE,
  results per job), step 15's phone check and docs (Task 8 of
  `docs/plan-android-step-15.md`), then sort by distance (roadmap §8 item 9) and
  notifications (item 10); the 8a step 3 check. Previous note: `docs/history.md`,
  2026-11-10.
- Priority order and small open items: `docs/roadmap.md` §8; CI's deferred minors are in
  the `docs/plan-ci.md` Log.

## 2026-11-10 — Where we were after CV layout B and the researched CV wording (from CLAUDE.md)

- **CV layout B is on the Asus** (server `cfbda48`, app `d17d9b4`; rollback target
  `1169606`, no schema change): the classic Hungarian layout, birth date + licence line,
  the line under the name in the CV's language, a profile-style summary (who /
  Erősségeim / Célom, under 35 words), 2–3 verb bullets per job, no brackets. Prompt
  `cv-tailor-v7`. Plan + Log: `docs/plan-cv-layout.md`. Preview tool:
  `uv run python local/preview_cv.py [--fixed-master] [decision]` (git-ignored; the local
  prompt on the live master CV, page 1 as PNG in `local/preview/`).
- **The author's master CV to-do** (phone): licence out of Képesítések, English level
  with proof, "pályakezdő" out of the goal, the MATE programme + ongoing or not, 1–2
  results per job (the biggest gap left). Then one English CV as a check.
- **Step 15 (CV mirror) is deployed** (schema 12, 2026-10-31; rollback point
  `job-finder-2026-10-30.db`), but its **phone check** and its docs (history entry,
  roadmap item 9, architecture) are still open: Task 8 of `docs/plan-android-step-15.md`
  (that file has an uncommitted deploy note).
- **Next after that:** sort by distance (`docs/roadmap.md` §8, item 9), then
  notifications (item 10). Still to try on a real application: the 9e email marks the job
  applied, and the step-12 file picker.
- **Open check: 8a step 3** (scraper vs. alerts count, method in `docs/history.md`,
  2026-10-27), then decide on the profession.hu adapter (`docs/roadmap.md` §8).
- Priority order and small open items: `docs/roadmap.md` §8. Small leftovers: the Logs of
  Android steps 6–8, 10a and 10b, and the plans' deferred minors.

## 2026-11-11 — CI and the four kinds of tests

- GitHub Actions runs the five checks on every push, then the end-to-end tests (Chromium
  through Playwright on the real server: feed order, swipe right → Saved, swipe left,
  the detail; and the collect from an alert email) and the benchmarks (ranking and
  `/api/feed` on 10,000 made-up jobs). Badge and "Testing" section in the README.
  Design `docs/superpowers/specs/2026-11-11-ci-and-test-kinds-design.md`, plan + Log
  `docs/plan-ci.md`. No app code changed, no deploy needed.
- The Locust load test found that feed requests at the same time slow each other down
  far too much (roadmap §8, small open items, 9).

## 2026-10-29 — Where we were after Android step 14 (job types edited in the app) (from CLAUDE.md)

- **Step 14 is on the Asus** (server `48c0961`, app `5aa9dd4`; rollback target `0fab000`,
  no schema change): Filters' job types are chips (✕ removes, a field + Add adds),
  saved by `POST /api/filters/families`; the next morning run re-reads the open jobs
  with the new list. `prefs import` still replaces them. Plan + Log:
  `docs/plan-android-step-14.md`.
- **Next: the phone check of step 14** (install from Android Studio, try ✕ and Add, then
  `job-finder prefs list` on the Asus; after a morning run the reasons use the new list),
  then **the author's change ideas** for it. Then the **CV** (one language at a time with
  a switch, an edit that changes both, a visible edit button), later **sort by distance**
  (`docs/roadmap.md` §8, item 9), then notifications (item 10).
- **Still to try on a real application:** the 9e email marks the job applied, and the
  step-12 file picker (profession.hu upload → ☰ → Job Finder → Approved CVs).
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase
  numbers. Small leftovers: the Logs of Android steps 6–8, 10a and 10b, and the
  9b/9c/9d/step-12/9e/step-13 plans' deferred minors.

## 2026-11-10 — CV layout B and the researched CV wording (deployed)

- **Deployed** `1925e2d` (2026-11-09, after a backup with the old code →
  `/srv/job-finder-backups/job-finder-2026-11-09.db` at 18:20), then `4fe38af`,
  `9f666e7`, `57c0139`, `7c3b48e`, `cfbda48` (2026-11-10) with `git pull` and a restart of
  `job-finder-web` and `job-finder-worker`. No schema change, no dependency change.
  **Rollback target:** `1169606` (code only; the backup is a spare).
- What: the tailored CV's layout B (section names in a left column, dates in their own
  column with the place under them), the line under the name in the CV's language,
  birth date and driving licence as contact fields (phone app's CV screen), and the
  summary, bullets and skills reworded after a source check. Details and rulings:
  `docs/plan-cv-layout.md` (Log); design: `docs/superpowers/specs/2026-11-09-cv-layout-design.md`.
- App repo: `d17d9b4` (a test only; the fields come from the server's field list).

## 2026-10-29 — Where we were after Android step 13 (the author's phone fixes, part 1) (from CLAUDE.md)

- **Step 13 is on the phone** (app `f71b7ed`, rollback target `13e1995`; app only, no
  server change): a permanent Undo between Not interested and Interested, 4 s snackbars,
  List's sort chips (Recommended, Salary, Newest, Less experience), Saved split into Saved
  and Applied, and screens that open with their last data. Plan + Log (rulings, one
  deferred minor): `docs/plan-android-step-13.md`.
- **Next: the rest of the author's phone list** (`docs/roadmap.md` §8, item 9), each its
  own plan, in this order: **in-app Filters** (pick job types; a server endpoint saves
  them), then the **CV** (one language at a time with a switch, an edit that changes both,
  a visible edit button), later **sort by distance**. Then notifications (item 10).
- **Still to try on a real application:** the 9e email marks the job applied, and the
  step-12 file picker (profession.hu upload → ☰ → Job Finder → Approved CVs).
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase
  numbers. Small leftovers: the Logs of Android steps 6–8, 10a and 10b, and the
  9b/9c/9d/step-12/9e/step-13 plans' deferred minors.

## 2026-10-29 — Where we were after 9e (part 5, the "you applied" email) was deployed (from CLAUDE.md)

- **The "you applied" email marks the job applied** (`6e06a16`; rollback target
  `5065f7b`, no schema change). A Gmail filter forwards profession.hu's "Jelentkezés
  sikeresen elküldve" from the personal inbox to the alerts inbox; the collect matches it
  by title + company to the one liked job (the email has no ad id) and does what "Mark
  applied" does. Whose: `email` under `[profiles.<name>]` in `sources.toml`. Plan + Log
  (deferred minors): `docs/plan-phase-9e-applied-email.md`. Still to try on a real
  application: the email marks it, and the step-12 file picker (pick → upload → gone).
- **Next: notifications and their settings** (`docs/roadmap.md` §8, item 9): the phone
  hears when an email marked a job applied, and more; its own design and plan. The cover
  letter is later.
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase
  numbers. Small leftovers: the Logs of Android steps 6–8, 10a and 10b, and the
  9b/9c/9d/step-12/9e plans' deferred minors.

## 2026-10-28 — Where we were after Android step 12 (part 4) was deployed (from CLAUDE.md)

- **The CV is in the Android app** (server `fd2474e`, app `13e1995`; rollback target
  `ced176d`, no schema change). Me → Master CV (sections that open one at a time), Me →
  Photo (crop step), Saved's CV icon and button, Check CV, a "CV ready" notification
  (WorkManager, 15 min), approved CVs in Android's file picker. The CV headline is the
  job's title. Plan + Log (deferred minors): `docs/plan-android-step-12.md`. Still to try
  on a real application: the file picker (pick → upload → gone after Mark applied).
- **Next: part 5** of `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md` (the
  "you applied" email and clean-up), with its own plan; it needs a real confirmation
  email from the inbox. The cover letter is later (`docs/roadmap.md` §8).
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase
  numbers. Small leftovers: the Logs of Android steps 6–8, 10a and 10b, and the
  9b/9c/9d/step-12 plans' deferred minors.

## 2026-10-28 — Where we were after the CV photo (9d) was deployed (from CLAUDE.md)

- **CV photo (9d) is live on the Asus** (`e97ff15`; rollback target `26548d8` plus the
  schema-10 backup `job-finder-2026-10-28.db`, see `docs/history.md`). Schema 11. Me →
  CV → Photo (Edit, Remove); the browser crops and shrinks it, the worker puts the
  current photo into every tailored CV (9c, look B). Web app only. Plan + Log (deferred
  minors): `docs/plan-phase-9d-cv-photo.md`.
- **Next: part 4** of `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md` (the
  CV screens in the Android app), with its own plan. A few details of the photo are off
  (I'll list them); they get fixed in the app there. The cover letter is later
  (`docs/roadmap.md` §8).
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- The Android app is finished (`docs/plan-android-app.md`; repo
  `Tardosakan/job-finder-android`, its own `CLAUDE.md`). Priority order and small open
  items: `docs/roadmap.md` §8; it overrides the phase numbers. Small leftovers: the Logs
  of Android steps 6–8, 10a and 10b, and the 9b/9c/9d plans' deferred minors.

## 2026-10-28 — Android step 12: the CV in the app (part 4)

**Deployed on the Asus** 2026-10-28 (`fd2474e`; app `13e1995` installed from Android
Studio). Rollback target `ced176d`; no schema change, so no backup step. The author's
phone check passed (photo crop, Master CV sections, Saved, the notification, the check
screen).

Built on branch `step-12-cv-app` in both repos (plan `docs/plan-android-step-12.md`, spec
`docs/superpowers/specs/2026-10-28-cv-in-android-app-design.md`). Server: the CV headline
is the liked ad's title (`cv/headline.py`), and JSON for the app (`/api/cv/view`,
`/api/tailored/{id}/view`, `SavedRowOut.cv`); no schema change. App: one slide for every
screen, no score anywhere, Saved's CV icon and button, Master CV with sections that open
one at a time, Photo with a crop step, Check CV, a "CV ready" notification (WorkManager,
15 min), and Job Finder in the file picker (a `DocumentsProvider`).

## 2026-10-28 — Where we were after the tailored CV (9c) was deployed (from CLAUDE.md)

- **Tailored CV (9c) is live on the Asus** (`ec25938`; rollback target `3a550a4` plus the
  schema-9 backup `job-finder-2026-10-28.db`, see `docs/history.md`). Schema 10. A like
  (or "Make CV" on Saved) has the worker write a CV for that ad (Sonnet, about $0.03),
  checked with 🔴/🟡 marks on `/cv/tailored/{id}`, approved, rendered with Typst (look B:
  Lato, teal, a round photo slot left empty). Web app only; the Android app gets it in
  part 4. Plan + Log (final review, deferred minors): `docs/plan-phase-9c-tailored-cv.md`.
- **Next: the photo upload** for the CV's photo slot (`render_pdf(photo=...)` is ready;
  storing it per account needs a migration), with its own short plan. Then part 4 of
  `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`. The cover letter is
  later (`docs/roadmap.md` §8).
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- The Android app is finished (`docs/plan-android-app.md`; repo
  `Tardosakan/job-finder-android`, its own `CLAUDE.md`). Priority order and small open
  items: `docs/roadmap.md` §8; it overrides the phase numbers. Small leftovers: the Logs
  of Android steps 6–8, 10a and 10b, and the 9b/9c plans' deferred minors.

## 2026-10-28 — CV photo (9d) deployed on the Asus

- Built from `docs/plan-phase-9d-cv-photo.md` (Me → CV → Photo: Edit, Remove; the
  browser crops and shrinks it; the worker puts the current photo in every CV). Final
  review: 0 Critical, 1 Important (Approve skipped a photo set after the draft), fixed.
- Deployed `e97ff15` at ~16:15: timers, web and worker stopped; this morning's backup
  renamed to `job-finder-2026-10-28-schema9.db` (9c's rollback point), then a backup with
  the old code → `job-finder-2026-10-28.db` at 16:15, schema 10; `git pull`,
  `uv sync --frozen`, 1337 tests passed, `init` → schema 11; all four units active.
- **Rollback target:** `26548d8` plus `/srv/job-finder-backups/job-finder-2026-10-28.db`
  (taken 16:15, before the migration).
- Tried on the phone: works. A few details are off; the author fixes them in the Android
  app later (part 4).

## 2026-10-28 — Tailored CV (9c) deployed on the Asus

- Tried on the dev PC first (made-up CV, real API): two CVs, a made-up tool and number
  in a bullet turned 🔴 at once, approve → PDF. Then a new look (B, picked from three
  mockups): Lato shipped in `cv/fonts/`, teal accent, a round photo slot (empty until
  photos can be uploaded). Final review: 0 Critical, 5 Important, all fixed.
- Deployed `a080fa7` at ~15:30 in a maintenance window (timers, `job-finder-web` and
  `job-finder-worker` stopped; backup with the old code by starting
  `job-finder-backup.service` by hand → `job-finder-2026-10-28.db` at 15:26, schema 9;
  `git pull`, `uv sync --frozen` (adds `typst`), 1313 tests passed, `init` → schema 10;
  the worker unit copied again (new description); all four units active).
- **Rollback target:** `3a550a4` plus `/srv/job-finder-backups/job-finder-2026-10-28.db`
  (taken 15:26, before the migration; the 06:30 backup of 2026-10-29 is schema 10).
- First real CV from the web app: rendered under the worker's hardened unit (no network,
  `ProtectSystem=strict`), no photo as designed. Found: the summary spoke about the
  author ("…, aki helyszíni technikusként …") while the bullets were first person.
  Fixed in `ec25938` (`cv-tailor-v2`, checked with one real call on the dev PC, $0.02),
  deployed with `git pull` and a restart of the worker and web units (no migration).

## 2026-10-27 — Where we were after the master CV (9b) was deployed (from CLAUDE.md)

- **Master CV + worker (9b) are live on the Asus** (`c70c801`; rollback target `34924fe`
  plus the schema-8 backup `job-finder-2026-10-27.db`, see `docs/history.md`). Schema 9;
  `job-finder-worker.service` runs. The real CV is read, approved and translated to
  English ($0.14 on Opus). The CV pages are in the web app only (`/cv`); the Android app
  gets them in part 4. Plan + Log (deferred minors): `docs/plan-phase-9b-master-cv.md`.
- **Next: part 3** of `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`
  (tailored CV + cover letter), with its own plan. Open choices from the 9b review: Opus
  vs a cheaper model for CV reading, and the deferred minors in the 9b plan's Log.
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- The Android app is finished (`docs/plan-android-app.md`; repo
  `Tardosakan/job-finder-android`, its own `CLAUDE.md`). Priority order and small open
  items: `docs/roadmap.md` §8; it overrides the phase numbers. Small leftovers: the Logs
  of Android steps 6–8, 10a and 10b.

## 2026-10-27 — Where we were after the master CV (9b) was built (from CLAUDE.md)

- **Master CV + worker (9b) is built and on `main` (`e6df0f7`), not deployed yet.**
  Plan + Log: `docs/plan-phase-9b-master-cv.md`. Schema 9 (`ai_requests`, `master_cvs`),
  `job-finder worker` with its own unit `job-finder-worker.service`, the phone page
  Me → Master CV. Tried on the dev PC with a made-up CV against the real API ($0.08).
- **Next: deploy 9b on the Asus**, plan Task 6 steps 3–4: maintenance window (stop the
  timers, `job-finder-web`), backup with the old code, `git pull`, `uv sync --frozen`,
  `uv run job-finder init` (→ schema 9), install and enable the worker unit
  (`docs/plan-deploy-asus.md` B12), start everything, then upload the real CV from the
  phone, check, approve, check the English draft. Rollback target `34924fe` plus that
  day's schema-8 backup; record it in `docs/history.md`. Then `/graphify . --update`.
- **After that: part 3** of `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`
  (tailored CV + cover letter), with its own plan. Open choices from the 9b review: Opus
  vs a cheaper model for CV reading, and the deferred minors in the plan's Log.
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8.
- The Android app is finished (`docs/plan-android-app.md`; repo
  `Tardosakan/job-finder-android`, its own `CLAUDE.md`). Priority order and small open
  items: `docs/roadmap.md` §8; it overrides the phase numbers. Small leftovers: the Logs
  of Android steps 6–8, 10a and 10b.

## 2026-10-27 — Master CV (9b) deployed on the Asus

- Deployed `c70c801` at ~22:30 in a maintenance window (timers and `job-finder-web`
  stopped; backup with the old code by starting `job-finder-backup.service` by hand →
  `job-finder-2026-10-27.db`, schema 8; `git pull`, `uv sync --frozen` (adds `pypdf`),
  `init` → schema 9; worker unit installed and enabled per `docs/plan-deploy-asus.md`
  B12; all four units active).
- **Rollback target:** `34924fe` plus `/srv/job-finder-backups/job-finder-2026-10-27.db`
  (taken 22:29, before the migration; the 06:30 backup of 2026-10-28 is schema 9).
- First real run: the real CV uploaded from the phone (web app; the Android app has no CV
  screens until part 4), read (request #1), approved, translated to English (request #2;
  the first translation failed a check and the retry passed). Cost on
  `claude-opus-5-5`: 2 logged calls (a translation and its retry log as one row),
  ≈ $0.14.
- Found: the file picker shows only PDFs (`accept="application/pdf"`), so a CV still in
  Word or only on the PC shows "no files".

## 2026-10-27 — Where we were after accounts (9a) (from CLAUDE.md)

- **Accounts (9a) are live on the Asus** (`e4ad6c0`; rollback target `b273413` plus the
  schema-7 backup of 2026-10-27, see `docs/history.md`). One account = one person; the
  phone's Tailscale login picks it (`job-finder account login|add|list`, global
  `--account`). Collection is shared, ranking per account. Plan + Log (with the deferred
  review minors): `docs/plan-phase-9a-accounts.md`.
- **Next: the CV work**, parts 2–5 of `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`
  (master CV + worker, tailored CV + cover letter, phone file picker, the "you applied"
  email), each with its own plan; part 2 first. It goes ahead of share-to-app (8d) and the
  design pass.
- **Open check: 8a step 3.** Re-run the scraper vs. alerts count on ~2026-10-31 (method in
  `docs/history.md`, 2026-10-27), then decide whether the profession.hu adapter stays on
  and record it in `docs/roadmap.md` §8. Run #22 (2026-10-28) should be `ok`
  (`runs --limit 1` in `/srv/job-finder`).
- The Android app is finished (`docs/plan-android-app.md`; repo
  `Tardosakan/job-finder-android`, its own `CLAUDE.md`). Priority order and small open
  items: `docs/roadmap.md` §8; it overrides the phase numbers. Small leftovers: the Logs
  of Android steps 6–8, 10a and 10b.

## 2026-10-27 — Master CV and the worker (9b) built

- `docs/plan-phase-9b-master-cv.md`, branch `phase-9b-master-cv`. Schema 9
  (`ai_requests`, `master_cvs`), `job-finder worker` + `job-finder-worker.service`, the
  Master CV page (Me → Master CV). The uploaded PDF lives in the DB until the CV is
  approved: **backups taken in between hold it for up to 14 days** (rotation).
- Tried on the dev PC with a made-up CV against the real API: import, approval,
  translation; $0.08. That run found the API refusing the first import schema ("compiled
  grammar is too large": nullable unions) and Hungarian soft skills left untranslated;
  both fixed (plan Log).

## 2026-10-27 — Accounts (9a) deployed

- `docs/plan-phase-9a-accounts.md`, commits `7e1a991..e4ad6c0`. One account = one
  person: the phone's Tailscale login picks it (`profiles.login`, schema 8);
  `ALLOWED_TAILSCALE_LOGIN` is gone. Collection is shared, ranking per account.
- Deployed on the Asus: `e4ad6c0`. **Rollback target `b273413`**, together with the
  schema-7 backup taken just before the migration:
  `/srv/job-finder-backups/job-finder-2026-10-27.db` (rotation deletes it after 14 days;
  copy it elsewhere to keep it). Rolling back also needs `ALLOWED_TAILSCALE_LOGIN` back
  in `.env`.
- Checked on the phone: same feed, swipe + undo, Saved.

## 2026-10-27 — Where we were after the README screenshot (from CLAUDE.md, written 2026-10-27)

- **The native Android app is finished** (Kotlin + Jetpack Compose, steps 1–11 of
  `docs/plan-android-app.md`, each plan's Log has the findings). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android`
  (WSL: `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
  The README shows it (`docs/img/phone-app.png`, from the app's previews with sample jobs).
- **Email alerts work.** Run #22 (2026-10-28) is the first with `b273413` (rollback target
  `e2702bf`): it should be `ok` (`runs --limit 1` in `/srv/job-finder` on the Asus).
- **Next: 8a step 3** (does the profession.hu adapter stay on?). Scraper vs. alerts on
  2026-10-27 (profession jobs since run #18, split by `alert_text IS NULL`): 25 of 44 came
  in an alert. Of the 19 scraper-only: 5 older ads (alerts never send those), 10 too fresh
  to judge, 4 real gaps (service-desk L1 jobs, *Üzleti támogató központok*: the author adds
  an alert for that category). Re-run the count on ~2026-10-31, then decide and record it
  in `docs/roadmap.md` §8. No likes yet in either group.
- Then by priority: share-to-app (8d), editing filters in the app, profiles (9a).
  Small leftovers: the Logs of Android steps 6–8, 10a and 10b, and `docs/roadmap.md` §8.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Where we were after the alert-warning fix (from CLAUDE.md, written 2026-10-27)

- **The native Android app is finished** (Kotlin + Jetpack Compose, steps 1–11 of
  `docs/plan-android-app.md`, each plan's Log has the findings). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android`
  (WSL: `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
- **The forwarded email alerts work** (runs #18–#21 read 5 alerts, 45 jobs). Since
  `b273413` (deployed 2026-10-27, rollback target `e2702bf`) non-alert emails are skipped
  without a warning; run #22 should be `ok` (check with `runs --limit 1`).
- **Next:** 8a step 3 (does the profession.hu adapter stay on?); the README phone screenshot.
- Then by priority: share-to-app (8d), editing filters in the app, profiles (9a).
  Small leftovers: the Logs of Android steps 6–8, 10a and 10b, and `docs/roadmap.md` §8.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Where we were after Android step 11 (from CLAUDE.md, written 2026-10-27)

- **The native Android app is finished** (Kotlin + Jetpack Compose, steps 1–11 of
  `docs/plan-android-app.md`, each plan's Log has the findings). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android`
  (WSL: `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
  It does what the web app does; since step 11, 28 Compose UI tests run on the PC with
  Robolectric inside its checks. Rollback target on the Asus: `767a246`.
- **Next: the forwarded email alerts.** The last run (2026-10-26) left 7 emails in the inbox
  (sender or DKIM not verified: info@profession.hu, Google), so they still aren't read
  (`docs/plan-phase-8a-2.md`). Then 8a step 3; the README phone screenshot.
- Then by priority: share-to-app (8d), editing filters in the app, profiles (9a).
  Small leftovers: the Logs of Android steps 6–8, 10a and 10b, and `docs/roadmap.md` §8.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Alert emails confirmed; non-alerts skipped quietly (deployed)

The "7 emails left in the inbox" warning (runs #18–#21) was noise: those runs read every
forwarded alert (5 alerts, 45 postings with email text). The 7 were Google account notices
and an employer's reply from `info@profession.hu`. `b273413`: an email from a sender no
alert parser claims is skipped with a log line and left in the inbox; a claimed sender
that fails DKIM still warns. Deployed on the Asus the same day (1008 tests passed there;
code only, no migration); rollback target `e2702bf`. Roadmap 11 now notes reading those
replies and single offers for application status (`docs/plan-phase-8a-2.md`).

## 2026-10-27 — Where we were after Android step 10b (from CLAUDE.md, written 2026-10-27)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (steps 1–11, step 10 split into 10a and 10b, done in
  order). App repo `Tardosakan/job-finder-android` at
  `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–10b done**, their plans' Logs have the findings: the Feed (swipe cards or a
  list), decide with Undo, the detail, Saved and Mark applied, Hilt, the web's look; since
  10b the run status line, Filters (read-only), Me (greeting, the run's problems, Dark |
  Light kept in DataStore) and the empty Feed. Server `/api/status`, `/api/filters` and
  `hidden` deployed (rollback target `767a246`).
- **Next: step 11**, UI tests for the main screens (Compose UI testing). Write its task
  plan first. Steps 6–8's and 10a's small leftovers are in their Logs.
- Open: the last run (2026-10-26) warned that 7 emails were left in the inbox (sender or
  DKIM not verified: info@profession.hu, Google), so the forwarded alerts still aren't
  read (`docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Android step 11 done: UI tests; the Android path is finished

`docs/plan-android-step-11.md` (its Log has the findings). App only, no deploy. Robolectric
4.17 runs Compose UI tests on the PC inside `testDebugUnitTest` (Android 17 / SDK 37; the
`v2` `createComposeRule`; Espresso 3.7.0 and a JDK `--add-opens` to make it run). 28 tests
draw each stateless screen (Feed cards and list, the detail, Saved, Filters, Me) with
made-up jobs, tap and swipe, and check the texts (from `R.string`) and the reported
actions; each was seen failing once. `swipeLeftPassesTheTopJob` written by Claude at the
author's request. The unit tests went from 4 s to 23 s. App commits `2313678`..`dbaad08`.

## 2026-10-27 — Where we were during Android step 10b (from CLAUDE.md, written 2026-10-27)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (steps 1–11, step 10 split into 10a and 10b, done in
  order). App repo `Tardosakan/job-finder-android` at
  `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–10a done**, their plans' Logs have the findings: the Feed (swipe cards or a
  list), decide with Undo, the detail, Saved and Mark applied, Hilt, the web's look.
- **Step 10b in progress** (`docs/plan-android-step-10b.md`, ticked boxes = done): the
  server's `/api/status` and `/api/filters` are deployed (rollback target `767a246`); the
  theme choice is kept in DataStore (Cards | List is not: the app opens on Cards, my
  choice); the run status line, the Me button with its problem dot, Filters (read-only)
  and Me (greeting, the run's problems, Dark | Light). Claude wrote `statusLine()` at my
  request. I wrote `greeting()`, `signOf()`, `signed()`, `baseUrl()`.
- **Next: 10b Task 6**, the empty Feed ("That's all for today", hidden count, next run,
  Check filters; `/api/feed` already sends `hidden`), its phone check; then Task 7 (wrap
  up). Steps 6–8's and 10a's small leftovers are in their Logs.
- Open: the last run (2026-10-26) warned that 7 emails were left in the inbox (sender or
  DKIM not verified: info@profession.hu, Google), so the forwarded alerts still aren't
  read (`docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Android step 10b done: Filters, Me, the run status

`docs/plan-android-step-10b.md` (its Log has the findings). Server: `GET /api/status`
(the latest run's level, time, new jobs, problems; the next run), `GET /api/filters` (the
Filters page's lines and counts, through a shared `filters_now()`), `hidden` in
`/api/feed`; deployed web-only `35c2618`, rollback target `767a246`. App: the Dark | Light
choice kept in DataStore (Cards | List is not: Cards at every start, the author's choice);
the run status line or "still going" banner under the Feed's bar (`statusLine()`, written
by Claude at the author's request); Filters (read-only) and the Me button with its problem
dot in the bar; Me (the greeting, the run's problems, Filters, Dark | Light); the empty
Feed ("That's all for today", the hidden count, the next run, Check filters), not shown
while the run is going. App commits `a45f2b1`..`fb640e5`.

## 2026-10-27 — Where we were after Android step 10a (from CLAUDE.md, written 2026-10-27)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (steps 1–11, step 10 split into 10a and 10b, done in
  order). App repo `Tardosakan/job-finder-android` at
  `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–10a done** (`docs/plan-android-step-1.md` … `-step-10a.md`; their Logs have
  the findings): the Feed from the Asus (`GET /api/feed`) as swipe cards or a list, with
  loading, errors and pull to refresh; decide with Undo (`POST /api/decisions`); a tap
  opens the detail (`GET /api/jobs/{id}`, Navigation 3); Saved opens ads and marks them
  applied. Hilt (KSP) builds everything. Since 10a it looks like the web: its colours
  (light/dark follow the phone), Instrument Sans, the web's top bars (no bottom bar; Feed
  "N to decide" + a Saved button), Saved's stage chips, the web card's richer front. I
  wrote `greeting()` (only logged now; 10b shows it on Me), `signOf()`, `signed()`,
  `baseUrl()`.
- **Next: step 10b**, Filters (read-only), Me (Dark | Light and Cards | List kept in
  DataStore; the greeting), the run status line and banners, the Filters icon and the Me
  button with its problem dot in the Feed's bar (`GET /api/filters`, `GET /api/status`).
  Write its task plan first. Steps 6–8's and 10a's small leftovers are in their Logs.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Where we were after Android step 9 (from CLAUDE.md, written 2026-10-27)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps, done in order). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android` (WSL:
  `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–9 done** (`docs/plan-android-step-1.md` … `-step-9.md`; their Logs have the
  findings): the Feed from the Asus (`GET /api/feed`) as swipe cards or a list (a Cards |
  List switch on one page), with loading, errors and pull to refresh; drag a card or use
  its buttons to decide, with Undo (`POST /api/decisions`); a tap opens the detail
  (`GET /api/jobs/{id}`, Navigation 3); a bottom tab bar (Feed, Saved); Saved opens ads in
  the browser and marks them applied. Hilt (KSP) builds everything. I wrote `greeting()`,
  `signOf()`, `signed()`, `baseUrl()`.
- **Next: step 10**, Filters (read-only), Me (theme, DataStore) and the run status
  (`GET /api/filters`, `GET /api/status`). Write its task plan first. It should also bring
  the web's layout: top bars, stage chips, colours, fonts, the web card's richer front
  (facts, tasks, requirements, posted date: needs more fields in `/api/feed`), and remember
  Cards | List. Steps 6–8's small leftovers are in their Logs.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Android step 10a done: the web's look

`docs/plan-android-step-10a.md` (its Log has the findings). Step 10 was split with the
author: 10a the look, 10b the screens (Filters, Me, run status, DataStore). Server:
`/api/feed` rows carry the card's fields (company, posted, facts with icons, tasks,
requirements, salary lines) and `to_decide` (all jobs, past the 100 cap); deployed
web-only `767a246`, rollback target `e6371fe`. App: the web's colours in a Material 3
`ColorScheme` (dynamic colour off; light or dark follows the phone), the warning colour in
`JobFinderColors` (a `CompositionLocal`), Instrument Sans (variable TTF, scores
semi-condensed); the web's top bar instead of the bottom tab bar ("Feed · N to decide" with
a Saved button; Saved with Back and its count; `openSaved()`/`closeSaved()`); Saved's
stage chips; the card's richer front (fact tags, whole key tasks through `WholeItems` and
`wholeItemsThatFit()`, requirements dropped under 480 dp, the salary foot). Final review:
three important findings fixed (`05eecb5`), four minors in the Log. App commits
`4b3cb38`..`05eecb5`.

## 2026-10-27 — Where we were after Android step 8 (from CLAUDE.md, written 2026-10-27)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps, done in order). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android` (WSL:
  `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–8 done** (`docs/plan-android-step-1.md` … `-step-8.md`; their Logs have the
  findings): the Feed list from the Asus (`GET /api/feed`) with loading, errors and pull to
  refresh; a tap opens the detail (`GET /api/jobs/{id}`, Navigation 3), whose "Not for me"
  / "Interested" decide the job with Undo (`POST /api/decisions`); a bottom tab bar (Feed,
  Saved) on one back stack; Saved opens ads in the browser and marks them applied. Hilt
  (KSP) builds everything now: `AppModule` (repository, `ErrorLog`), `@HiltViewModel`s
  (the detail's by assisted injection), `hiltViewModel()` in `AppNav`. I wrote
  `greeting()`, `signOf()`, `signed()`, `baseUrl()`.
- **Next: step 9, the swipe cards** (what I want most). Write its task plan first.
  Steps 6–8's small leftovers are in their Logs. Step 10 should bring the web's layout
  (top bars, stage chips, colours, fonts), not only the theme.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-27 — Android step 9 done: swipe cards

`docs/plan-android-step-9.md` (its Log has the findings). App only, no API change, no
deploy, no new library. The Feed tab has a Cards | List switch (Material 3 segmented
button, styled like the web's; `rememberSaveable`, Cards by default) on one page: the
header and switch stay, only the part below changes. `CardStack` shows the top card and
the next one peeking behind; the top card drags sideways (`pointerInput` +
`detectHorizontalDragGestures`, an `Animatable` offset drawn with `graphicsLayer`), tilts
up to 3°, shows its intent from 40 dp, and past 30 % of its width flies out and calls
`FeedViewModel.decide()`; the buttons fly it out too. `swipeOnRelease()` holds the rule
(written by Claude at the author's request). The card shows the Feed row's fields; the
web's richer front comes with step 10. App commits `4bc0870`..`adfa5ac`.

## 2026-10-26 — Where we were after Android step 7 (from CLAUDE.md, written 2026-10-26)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps, done in order). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android` (WSL:
  `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–7 done** (`docs/plan-android-step-1.md` … `-step-7.md`; their Logs have the
  findings): the Feed list from the Asus (`GET /api/feed`) with loading, errors and pull to
  refresh; a tap opens the detail (`GET /api/jobs/{id}`, Navigation 3), whose "Not for me"
  / "Interested" decide the job with Undo (`POST /api/decisions`); a bottom tab bar (Feed,
  Saved) on one back stack; Saved (`GET /api/saved`, `SavedViewModel` per visit) opens ads
  in the browser and marks them applied (`POST /api/decisions/{id}/applied`, not
  optimistic). Wiring is still manual (`MainActivity`, `AppNav`). I wrote `greeting()`,
  `signOf()`, `signed()`, `baseUrl()`.
- **Next: step 8**, Hilt replaces the manual wiring (no API change). Write its task plan
  first. Steps 6–7's small leftovers are in their Logs. The swipe cards (step 9) are what
  I want most. Step 10 should bring the web's layout (top bars, stage chips, colours,
  fonts), not only the theme.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Android step 8 done: Hilt replaces the manual wiring

`docs/plan-android-step-8.md` (its Log has the findings). App only, no API change, no
deploy: Hilt 2.60.1 through KSP 2.3.12 (`JobFinderApp`, `@AndroidEntryPoint`);
`AppModule` provides the repository (`repositoryFor()`, `null` with no usable address,
`@Singleton`) and an `ErrorLog` (Logcat); the three ViewModels are `@HiltViewModel`, the
detail's by assisted injection (the job id); `AppNav` asks with `hiltViewModel()` in the
same stores as before. The tests still build the ViewModels by hand. Final review: no
Critical or Important findings; four minors in the Log. App commits `ef3e67a`..`f5722cc`.

## 2026-10-26 — Android step 7 done: Saved and Mark applied

`docs/plan-android-step-7.md` (its Log has the findings). Server: `GET /api/saved`
(`SavedOut`, rows from `display.saved_row()`) and `POST /api/decisions/{id}/applied` (the
PWA's handler, now answering `AppliedOut` with the display text "Applied 26 Oct"),
deployed web-only `ddb984a`, rollback target `f1df829`. App: a bottom tab bar (Feed,
Saved) on one back stack (`openTab()`: `[Feed]` or `[Feed, Saved]`); `SavedViewModel`
per visit; Mark applied is not optimistic (`marking` disables the button until the server
answers); `ScoreText` shared by both lists; a row opens its ad in the browser. Final
review: a tap on the disabled button fell through to the row and opened the ad; fixed.
The author wants the web's layout in the app: step 10.

## 2026-10-26 — Where we were after Android step 6 (from CLAUDE.md, written 2026-10-26)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps, done in order). App repo
  `Tardosakan/job-finder-android` at `C:\Users\laube\projects\job-finder-android` (WSL:
  `/mnt/c/...`); git from WSL only; its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–6 done** (`docs/plan-android-step-1.md` … `-step-6.md`; their Logs have the
  findings): the Feed list from the Asus (`GET /api/feed`) with loading, errors and pull to
  refresh; a tap opens the detail (`GET /api/jobs/{id}`, Navigation 3); the detail's "Not
  for me" / "Interested" decide the job (`POST /api/decisions`, Undo via
  `/api/decisions/{id}/undo`): the row goes at once, comes back if the save fails, and a
  snackbar offers Undo. `FeedViewModel` lives in `AppNav` (shared with the detail). Wiring
  is still manual (`MainActivity`). I wrote `greeting()`, `signOf()`, `signed()`,
  `baseUrl()`.
- **Next: step 7**, Saved and Mark applied: `GET /api/saved` and
  `POST /api/decisions/{id}/applied` on the server (deployed first), then a second list
  with its own ViewModel in the app. Write its task plan first. Step 6's small leftovers
  are in its Log. The swipe cards (step 9) are what I want most; they reuse step 6.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Android step 6 done: Interested / Pass, and Undo

`docs/plan-android-step-6.md` (its Log has the findings). Server: the PWA's `decide()` and
`undo()` also answer at `POST /api/decisions` and `/api/decisions/{id}/undo`
(`DecisionOut` / `UndoneOut`, same JSON), deployed web-only `5c3f100`, rollback target
`93edf8d`. App: the detail's "Not for me" / "Interested" bar; the Feed's ViewModel
(moved up to `AppNav`, the Activity's scope) removes the row at once and puts it back
(`putBack()`) if the save fails; `Ready.notice` drives a snackbar with Undo. Undo's POST
needs `@Headers("Content-Type: application/json")` (the CSRF check's 415). Final review:
a late Undo wiped a newer decision, and a decision before the Feed loaded (after Android
restarted the app on a detail) was dropped; both fixed.

## 2026-10-26 — Where we were during Android step 6 (from CLAUDE.md, written 2026-10-26)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps). App repo `Tardosakan/job-finder-android`
  at `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–5 done** (`docs/plan-android-step-1.md` … `-step-5.md`; their Logs have the
  findings): the app shows the real ranked jobs from the Asus (`GET /api/feed`) with
  loading, error and pull to refresh (`FeedViewModel` → `FeedRoute` → `FeedScreen`), and a
  tap opens the job's detail (`GET /api/jobs/{id}`, `JobDetailViewModel`) through
  Navigation 3 (`FeedKey` / `JobKey(id)` on the back stack). Wiring is still manual
  (`MainActivity`). I wrote `greeting()`, `signOf()`, `signed()`, `baseUrl()`.
- **Next: step 6**, Interested / Pass and Undo: `POST /api/decisions` and
  `POST /api/decisions/{id}/undo` on the server (deployed first), then sending data,
  optimistic updates and a snackbar in the app. Write its task plan first. Step 5's small
  leftovers are in its Log. The emulator still can't resolve `*.ts.net` (untried fix:
  `-dns-server 100.100.100.100`); the phone covers it.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Android step 5 done: tap a row for the job's detail

`docs/plan-android-step-5.md` (its Log has the findings). Server: `GET /api/jobs/{id}`
(`JobOut` from `job_out()` in `web/api.py`: the web detail view's texts; 404 for a job not
in the feed), deployed web-only `385d2c4`, rollback target `ff0789a`. App: Navigation 3
1.2.0. The back stack holds `FeedKey` / `JobKey(id)`; `NavDisplay` gives each entry its
own saved state and ViewModels; `JobDetailViewModel` follows step 4's pattern;
`problemOf()` maps a 404 to "gone". `openJob()` / `closeJob()` guard double taps. Final
review: a crash from a double tap on the ← arrow, fixed.

## 2026-10-26 — Where we were during Android step 5 (from CLAUDE.md, written 2026-10-26)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps). App repo `Tardosakan/job-finder-android`
  at `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–4 done** (`docs/plan-android-step-1.md` … `-step-4.md`; their Logs have the
  findings): the app shows the real ranked jobs from the Asus (`GET /api/feed`), with
  loading and error states and pull to refresh: `FeedViewModel` (one `StateFlow` of the
  sealed `FeedUiState`) → `FeedRoute` → `FeedScreen`; the jobs survive a turn of the phone.
  Wiring is still manual (`MainActivity`). I wrote `greeting()`, `signOf()`, `signed()`,
  `baseUrl()`.
- **Next: step 5**, tap a row for the job's detail: `GET /api/jobs/{id}` on the server
  (deployed first), then Navigation 3 in the app (routes, the back stack, passing an id).
  Write its task plan first. Step 4's small leftovers are in its Log. The emulator still
  can't resolve `*.ts.net` (untried fix: `-dns-server 100.100.100.100`); the phone covers it.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Where we were during Android step 4 (from CLAUDE.md, written 2026-10-26)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps). App repo `Tardosakan/job-finder-android`
  at `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–3 done** (`docs/plan-android-step-1.md` … `-step-3.md`; their Logs have the
  findings): the app shows the real ranked jobs from the Asus on my phone (`GET /api/feed`
  in `web/api.py`, deployed `c3ef345`; in the app `FeedApi` (Retrofit) → `FeedRepository`
  → `MainActivity` with `produceState`). The server address is in the app's git-ignored
  `local.properties`. I wrote `greeting()`, `signOf()`, `signed()`, `baseUrl()`.
- **Next: step 4**, loading and error states and pull to refresh: a `ViewModel` with one
  `StateFlow` and a sealed `UiState` (Loading / Ready / Error) replaces `produceState`;
  no API change. Write its task plan first. The emulator still can't resolve `*.ts.net`
  (untried fix: start it with `-dns-server 100.100.100.100`); the phone covers it.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Android step 4 done: loading, errors and pull to refresh

`docs/plan-android-step-4.md` (its Log has the findings). App only, no API change, no
deploy. `FeedUiState` (sealed: `Loading` / `Ready(jobs, refreshing, refreshFailed)` /
`Error(NoServer | LoadFailed)`) with the pure rules `startedState()` / `failedState()`;
`FeedViewModel` (one `StateFlow`, loads in `init`, ignores a refresh while loading, catches
only the three network/JSON exceptions, a factory for manual DI); `FeedRoute` collects the
state with `collectAsStateWithLifecycle`, `FeedScreen` draws a state inside Material 3's
`PullToRefreshBox`. A failed refresh keeps the jobs. New: lifecycle-viewmodel-compose and
lifecycle-runtime-compose 2.11.0. Checked on the phone (pull, rotation, Tailscale off).
App commits `e4bc06d`..`aa2bc86`.

## 2026-10-26 — Where we were during Android step 3 (from CLAUDE.md, written 2026-10-26)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps). App repo `Tardosakan/job-finder-android`
  at `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Steps 1–2 done** (`docs/plan-android-step-1.md`, `-step-2.md`; their Logs have the
  findings): the app shows 8 made-up jobs as a scrolling list on my phone (`Job`,
  `sampleJobs`, `JobRow`, `FeedScreen`); I wrote `greeting()`, `signOf()`, `signed()`.
- **Next: step 3**, the real Feed from the Asus: `GET /api/feed` in the web package
  (deployed first), then Retrofit + kotlinx.serialization in the app; the score comes as a
  number (the app signs it). The emulator can't resolve `*.ts.net` yet (fix in step 3).
  Write its task plan first.
- Not deployed: `d865169` fix(web), the Me page's run time after the end of summer time
  (web-only: pull + restart `job-finder-web` on the Asus; or with step 3's deploy).
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Android step 3 done: the real Feed from the Asus

`docs/plan-android-step-3.md` (its Log has the findings). Server: `GET /api/feed` (List's
rows as JSON: `posting_id`, `title`, `meta`, `score` as a number, `salary` or null;
`capped`, `run_in_progress`; `?sort=` takes List's sorts, an unknown one is a 422) in the
new `web/api.py`; `display.list_rows()` is the sort-then-cap shared with the List page.
**Deployed** 2026-10-26, web-only: `c3ef345` (with `d865169`, the run-time fix), 975 tests
on the Asus. **Rollback target: `748dcd1`.** App: Retrofit 3.0.0 + OkHttp 5.5.1 +
kotlinx.serialization 1.12.0; `FeedDto`/`FeedRowDto` and `FeedApi` (tested with
MockWebServer), `FeedRepository` (maps to `Job`; a fake API in tests), and `MainActivity`
loading with `produceState` (loading line, the jobs, or an error line + Logcat). The
server address comes from the git-ignored `local.properties` into `BuildConfig`. The
author wrote `baseUrl()`. Checked on the phone (real jobs; Tailscale off shows the error).
App commits `25e4953`..`fcb58b5`.

## 2026-10-26 — Where we were during Android step 2 (from CLAUDE.md, written 2026-10-26)

- **The native Android app** (Kotlin + Jetpack Compose), built together so I learn it.
  Design: `docs/plan-android-app.md` (11 steps). App repo `Tardosakan/job-finder-android`
  at `C:\Users\laube\projects\job-finder-android` (WSL: `/mnt/c/...`); git from WSL only;
  its checks and rules are in its own `CLAUDE.md`.
- **Step 1 done** (`docs/plan-android-step-1.md`, its Log has versions and findings): the app
  runs on my phone (USB) and the emulator, my first Kotlin function `greeting()`.
  The emulator can't resolve `*.ts.net` yet (fix in step 3).
- **Next: step 2**, a screen of made-up jobs (no network): write its task plan first.
- Not deployed: `d865169` fix(web), the Me page's run time after the end of summer time
  (web-only: pull + restart `job-finder-web` on the Asus).
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Android step 2 done: a screen of made-up jobs

`docs/plan-android-step-2.md` (its Log has the findings). In the app repo: a `Job` data class
and 8 made-up `sampleJobs` (tests: unique ids, the edge cases), `JobRow` (score, title,
company · place, salary) with four previews, and `FeedScreen` (a `LazyColumn` keyed by id,
the greeting on top, an empty message from `strings.xml`) as the start screen, checked on
the phone. The author wrote `signOf()` and `signed()` (scores with a real minus, 5 tests).
Decided: the API (step 3) sends the score as a number; the app signs it. Found and fixed
step 1's flaky `spotlessCheck` (its `**` targets walked `app/build/` while lint wrote there).
App commits `1b87ecd`..`29b3e6a`.

## 2026-10-26 — Where we were during Android step 1 (from CLAUDE.md, written 2026-10-23)

- **Restyle finished:** R0–R6 deployed (R6 = Saved as a list, `748dcd1`; `docs/history.md`).
- **Now: the native Android app** (Kotlin + Jetpack Compose), built together so I learn
  it; all new to me (no Kotlin/Android before). Design approved: `docs/plan-android-app.md`
  (11 steps, each one app feature + its `/api/...` endpoint + one new idea; separate repo
  `C:\Users\laube\projects\job-finder-android`, reachable from WSL under `/mnt/c/...`).
- **Now: step 1** (`docs/plan-android-step-1.md`, ticked boxes = done). Done 2026-10-24:
  Task 1 (Android Studio 2026.2.1, `JAVA_HOME`), Task 2 Steps 1–2 (Tailscale on Windows,
  the Asus is listed). **Resume at Task 2 Step 3/4:** open the web app in the Windows
  browser → outcome A (Feed) or B (403).
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-26 — Android step 1 done: the app runs on the phone

`docs/plan-android-step-1.md` (its Log has the versions and findings). The app repo:
[Tardosakan/job-finder-android](https://github.com/Tardosakan/job-finder-android) (private),
at `C:\Users\laube\projects\job-finder-android`, git from WSL only. Empty Activity
(Compose) project, Compose BOM 2026.09.00, `minSdk` 26; checks `spotlessCheck lintDebug
testDebugUnitTest assembleDebug` (ktlint through Spotless), README and `CLAUDE.md`. The
author's first Kotlin function `greeting()` greets by the time of day on the start screen
(7 JUnit tests). Tailnet login check: **outcome A** (the Windows browser opens the Feed);
the emulator does not resolve MagicDNS names yet (fix in step 3). Phone over USB.

Also: `fix(web)`: the Me page's run time used today's fixed UTC offset, so after the end of
summer time (25 Oct) older runs showed an hour early. Fixed and tested; **not deployed yet**
(web-only: pull + restart `job-finder-web`).

## 2026-10-23 — Where we were after R5 (from CLAUDE.md)

- Restyle (`docs/plan-restyle.md`, R0–R6, web-only, deploy = pull + restart
  `job-finder-web`): R0–R5 done and deployed (`docs/history.md`). R5 = List mode (sorts,
  salary box and bars, tags) plus speed fixes (ranking ~6x faster, static files cached,
  page transitions) and the Cards page no longer scrolls.
- **Decided: a native Android app** (Kotlin + Jetpack Compose), built together so I learn
  it. The web app stays the prototype; no web-only polish beyond phone checks.
  Order (`docs/roadmap.md` §8, priority 5): **next R6** (Saved as a list), then a JSON
  API on the Asus (its own plan), then the app screen by screen.
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot.
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-23 — Restyle R6 deployed: the restyle is finished

R6 (`docs/plan-restyle.md`): **Saved as a list**, one list group like List's rows: the
score from the swipe (the snapshot, not today's ranking), title with `open_in_new`,
"Company · Saved 21 Oct", and a stage line: "Applied 21 Oct" (`check_circle`), "Ad
closed", or a **Mark applied** text button. Applied wins over closed. A tap opens the ad
on its site (the title link covers the row; the button sits above it). Mark applied
turns the row into "Applied today"; if the server answers with an older date (another
tab), the page reloads. The old Saved card styles are gone. `saved_row()` and
`short_date()` in `web/display.py`. Checked on the phone.
**Rollback:** `10d3d64` (before R6); deployed `748dcd1`.

## 2026-10-23 — Where we were after R4 (from CLAUDE.md)

- Restyle (`docs/plan-restyle.md`, R0–R6, each web-only: no migration, deploy = pull +
  restart `job-finder-web`): R0–R4 done and deployed on the Asus (`docs/history.md`).
- After R4's phone check: no tab bar (the decision bar owns the bottom; Saved, Filters
  and a round Me button in the top bar; run problems as a dot on Me, the banner on Me),
  the card shows Requirements, no "Details" hint (`docs/design/README.md`).
- **Next: R5** (List mode). First decide where the Cards | List switch goes: the Feed's
  top bar is full (Saved, Filters, Me).
- Open: run #18 (2026-10-24) should read the first forwarded alert (DKIM passes,
  `docs/plan-phase-8a-2.md`); then 8a step 3; the README phone screenshot (now possible).
- Priority order and small open items: `docs/roadmap.md` §8; it overrides the phase numbers.

## 2026-10-23 — Restyle R5 deployed, the app made faster; next: a native app

R5 (`docs/plan-restyle.md`, decision 7; tasks in `docs/plan-restyle-r5.md`): the
**Cards | List** switch on its own row under the top bar (`jf_view` cookie, `?view=`),
and **List** as a comparing view: sort chips (Score · Salary · Newest · Less experience,
`?sort=`), a salary box (range and middle of the rows) and a salary bar per row, notes for
hourly and net pay, tags for experience, languages (orange outside the language rule) and
age; a tap opens the same detail, an Undo bar sticks to the bottom. `comparable_salary()`
(net ÷ 0.665, the AI's numbers as gross) was the author's design, written by Claude at
their request. `theme.js` became `prefs.js`. Quick filters and **Compare two jobs** were
tried in mockups and left out (Compare two → item 11, the application tracker).
Found on the phone check and fixed the same day: the **Cards page scrolled** in the
installed app (`.jf`'s `min-height: 100vh` beat `height: 100dvh`; now locked), pages were
**slow** (the Feed took 1.6 s on the Asus: every rule unglued the whole ad, and every
term ran its regex; now only the asked field is built, the unglued ad is cached and a
substring test comes first: 0.25 s), the phone **re-checked every CSS/JS/font file** on
each page (versioned files are now kept for good), and page changes **blinked** (Chrome's
view transitions now keep the top bar still). Checked on the phone.
**Rollback:** `13813d1` (before R5); last deploy `10d3d64`.
The author then chose a **native Android app** (Kotlin + Jetpack Compose), built together,
after R6 and a JSON API (`docs/roadmap.md` §8, priority 5).

## 2026-10-23 — Restyle R4 deployed

R4 (`docs/plan-restyle.md`): the **card** as designed (score and posted age from
`ad_age()`, the intent word and border while dragging, fact tags with icons and the warn
tag, up to three key tasks, the salary as amount + basis, the next card peeking), the
**decision bar** in words (Not for me · Undo · Interested) under the card and in the
detail, the "N to decide" count, the full-screen **detail** (score in the header, Key
tasks, Requirements, Why this score with weights and a total), the **hourly salary** with
a monthly estimate for full-time ads. `swipe.js` split into `detail.js` (dialog, decide,
undo, count) and `swipe.js` (drag only). Changed on the phone check: the next card shows
without waiting for the save (smoother swipes), no "Details" hint, Requirements on the
card, and **no tab bar** (Saved and a round Me button in the top bar; a run with problems
is a dot on Me and its banner moved to Me; `docs/design/README.md`). Checked on the phone.
**Rollback:** `c3e207a`.

## 2026-10-23 — Restyle R3 deployed

R3 (`docs/plan-restyle.md`): read-only **Filters** (`/filters`; every rule with its effect,
each hide rule's count, off rules with "Would hide N", via `rank/filters.py`
`hide_counts()`), the **Hidden tab removed** (nav: Feed · Saved · Me), the empty Feed with
the next run (`COLLECT_AT`, checked against the timer) and "Check filters". Checked on the
phone. **Rollback:** `44a4c46`.

## 2026-10-23 — Restyle R2 deployed

R2: dark by default over the design tokens, Instrument Sans and a Material Symbols subset
served from `web/static/fonts/` (no outside requests, tested), top bar, run status as a
line or a banner (`run_status()`), nav bar, **Me** with Dark / Light (`jf_theme` cookie,
read by the server), dark offline page (`sw.js` `offline-v2`). Checked on the phone.
**Rollback:** `197c74c`.

## 2026-10-23 — Email alerts: DKIM survives the Gmail forward

The 07:06 run's "could not verify sender or DKIM" warning was 9 non-alerts (Google account
notices, profession.hu application mail); a read-only header dump showed the first
forwarded alert with `dkim=pass header.i=@profession.hu` at the top. The forward filter now
passes only `allasertesito@profession.hu` (`docs/plan-phase-8a-2.md`).

## 2026-10-23 — Restyle R1 deployed

R1 (strings catalogue, parsed card salary, real minus sign) deployed on the Asus: pull +
restart `job-finder-web`; the salary format was checked on the phone. **Rollback:** `417cbc2`.

## 2026-10-23 — R4 hourly salary rule (plan only)

`docs/plan-restyle.md`, R4, "Salary, hourly jobs": the hourly figure is the main salary
("2 200 Ft · Gross/hr") with "≈ 387 000 Ft/mo" at the end of the line (× 176 for full-time,
the ad's weekly hours for part-time when known, otherwise none). A `weekly_hours` fact is
small open item 8 in `docs/roadmap.md` §8.

## 2026-10-22 — Restyle R0 + R1 (done and pushed)

Restyle (`docs/plan-restyle.md`, phases R0–R6, each web-only: no migration, deploy = pull +
restart `job-finder-web`): **R0** (8 components into the design system) and **R1** (strings
catalogue `web/strings/en.toml` + `tests/test_strings.py`; parsed card salary,
`parse_card_salary()` written by the author; real minus sign) done and pushed; R1 was
deployed the next day (above; steps: `docs/plan-restyle.md`, "Deploy and rollback").

## 2026-10-22 — Design pass approved

Design pass (`docs/design/README.md`): design system and clickable phone mockups
**approved 2026-10-22** (private Claude artifacts; source in `docs/design/`). One change at
approval: **no hidden-jobs view** in the app (no Hidden tab or filter); the Filters screen
shows how many jobs each hide rule hides, and `ranked --hidden` stays.

## 2026-10-22 — Ad-age penalty deployed (priority 2b)

`docs/plan-ad-age.md`: per-profile `older_than_days` steps, weight × steps passed; a
guessed-year profession.hu card date isn't trusted (`postings.posted_on_guessed`, schema 7,
backfilled by `posted_year_guessed()` from `sources/posted_dates.py`); swipes are re-ranked
as of their swipe day; `ad_age()` was written by the author. **Rollback:** `a882e18` + backup
`job-finder-2026-10-22.db`. Backfill: profession 131 guessed / 7 exact; #292 now −4.

## 2026-10-22 — Ranking field/role rule deployed (priority 2)

`docs/plan-ranking-families.md`: per-profile `role_families` + `role_family_other`
preferences, Haiku picks a family or "other" with `extract-v5:<list hash>`, +3 / −8,
`swipes --clear`; schema stays 6; `_role_family()` was written by the author. **Rollback
target:** `90c10f2`. 247 jobs re-read for $0.17. Small open items: `docs/roadmap.md` §8.

## 2026-10-22 — README / portfolio write-up (priority 1, mostly done)

Priority order set in `docs/roadmap.md` §8 (top); it overrides the phase numbers. The README
was rewritten for a recruiter; the old one is `docs/usage.md`. Still open: the phone
screenshot for the placeholder, taken by the author with invented or blurred ads and no
tailnet name.

## 2026-10-21 — Phase 8b deployed (ATS boards, place filter, cross-source dedup)

`docs/plan-phase-8b.md`, ATS boards: Greenhouse, Lever, Workable, Teamtailor + a per-profile
place filter for every source + cross-source dedup, schema 6. Deployed on the Asus
2026-10-21. Run #14: 194 new, 1317 outside the place filter, 114 read by AI, 113 from the
feed; the only warning was 6 Google notices, archived by the user; Veeva via Lever near the
top. `.env` on the Asus sets `JOB_FINDER_SOURCES` to the absolute path. `place_verdict()` was
written by the author.

Deferred: an edited board ad isn't re-read by the AI; a blocked board counts as a 0-job run
for the quiet warning; `countries_in` reads US state codes ("CA") as countries; Workable's
`Terms.url` is the help-center front page (swap in the exact article).

Ranking findings from run #14 (`docs/roadmap.md`, "Ranking tuning"): profiles need a
field/role rule ("Junior Payroll Specialist" reached +9 on entry level alone), and old ads
(posted 2022) need an age penalty. Both were fixed on 2026-10-22 (above).

## 2026-10-21 — Phase 8a step 2 deployed (IMAP email alerts, schema 5)

`docs/plan-phase-8a-2.md`: done, deployed on the Asus (run #13: login ok; `_block_fields()`,
place and salary by icon, was written by the user). Still open: the DKIM check on the first
forwarded profession.hu alert (the author reports back; `docs/plan-phase-8a-2.md`, "Deploy on
the Asus", step 4), then 8a step 3 (reconsider the profession adapter).

## 2026-10-20 — Phase 8a step 1 deployed (source adapters + `sources.toml`)

`docs/plan-phase-8a-1.md`: done, deployed on the Asus (runs #10 and #11 ok, terms line
logged). Next was `docs/roadmap.md` (stages A/B/C, phases 8–12; phase 8a started with the
source-adapter refactor). profession.hu's ÁSZF VI.1 forbids scraping; its adapter stays on
by the author's choice until the email-alert adapter works.

## 2026-10-19/20 — Card redesign + tap-for-details

`docs/plan-phase-7-cards.md`: done, deployed with 8a.1 (phone check passed: tap opens the
detail view, swiping still works).

## 2026-10-19 — Phase 7: phone swipe app over Tailscale

`docs/plan-phase-7.md`: complete (D1–D8: DB moved to `/srv/job-finder/data/`, schema 4;
`job-finder-web.service` behind `tailscale serve`; installed as a PWA; offline screen, alert
and reboot test passed; first real morning done, swipes counted on the Asus).

## 2026-10-18/19 — Deployed on the Asus

`docs/plan-deploy-asus.md`: read-only deploy key; system units outside the eCryptfs-encrypted
home; uv uses only its own Python; Discord alert when a service fails.

## 2026-10-17/18 — Phases 1–6

Phases 1–6 of `docs/design.md` (plans: `docs/plan-phase-1-4.md`, `docs/plan-phase-5-6.md`):
a daily collector for profession.hu saved searches that reads each new ad (ad page + Claude
Haiku facts) and ranks jobs by the user's preferences. Later phases (web swipe feed, CV
tailoring) come with their own plans and new numbered migrations.
