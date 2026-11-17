# The web app for iPhone testers: catch up with Android, Hungarian/English — Design

Date: 2026-11-17. Status: draft, waiting for the author's approval.
Replaces roadmap §8 item 14's "no catching up with Android" (the author, 2026-11-17).

## Intent and the why

Friends and other people (most of them Hungarian job seekers, many on iPhones) use the app
for real and tell the author in person what to improve. There is no Mac, so no iOS app: the
iPhone version is the web app, added to the Home Screen from Safari. Today the web app is
the prototype and lags the Android app; a tester on it would review an older, thinner app.
So the web app catches up with Android, works properly in iOS Safari, and speaks Hungarian
or English. The Android app gets the same language switch afterwards.

Success: a tester with an iPhone, shared into the tailnet, can do everything the author does
on Android (except the two things below), in Hungarian, without hitting a Safari bug the
author didn't know about; and no tester can run up the Claude bill.

## Goals

1. **A daily limit on Claude work per account**, before any tester gets in.
2. **Hungarian and English for the web app**: a per-account choice, every word from the
   catalogue, the JSON API's server-built labels in the same language.
3. **The web app does what the Android app does** (the list under "The gaps").
4. **It works in iOS Safari**, standalone from the Home Screen; WebKit runs in the tests.
5. **Tester setup**: the steps to share the Asus, make an account, add to Home Screen.
6. **Then the Android app**: the same HU/EN switch (Android's per-app language).
7. **Everyone searches for what they want** (the author, 2026-11-17): a My searches screen
   where each person adds and removes their own profession.hu keywords.
8. **The ad reading works for any field**, not only IT (roadmap §8 "Not tech-specific"
   items 1 and 2), before testers in other fields arrive.

## Non-goals

- A native iOS app; Compose Multiplatform for web; a rewrite into a single-page app
  (approach A was chosen, see Approaches).
- **Haptics** (iOS Safari has no vibration API) and **notifications** (the web unit has no
  outbound network, and notifications are on hold until the author asks).
- A feedback form: testers tell the author in person.
- Translating job ads: ads are shown as written (as today).
- Changing how CVs pick their language: the CV keeps its own EN | HU switch; the app
  language only changes the app's own words.
- New features beyond what Android has, except My searches (goal 7).
- Per-person email alerts or company boards as tester sources (roadmap 8a/8b stay the
  author's config for now).

## Anti-goals (a failure even if it works)

- A tester's spending is unbounded, or one tester sees another's data.
- The web app works in Chrome but breaks on the iPhone (zoom on input focus, content under
  the notch, a PDF that traps the standalone app with no way back, the edge swipe-back
  fighting the card drag).
- Half-translated screens: a Hungarian user meets English words in the app's own UI.
- The web stops being a quick place to try designs (no build step, plain JS, as now).

## Constraints (from `CLAUDE.md` and the code)

- All web rules stay: Tailscale login per account, JSON POSTs, CSRF, `query_only` GETs, no
  import of `enrich`, `pipeline`, `extract.ai`, `cv.*` AI/PDF modules or `worker`; CV and AI
  work only through `ai_requests` that `job-finder worker` picks up.
- CSS/JS through `static_url()`; bump `sw.js`'s `CACHE` when `offline.html` changes.
- Schema changes are new numbered migrations; only the CLI migrates.
- The real tailnet name never goes into the repo.
- The JSON API already does the work for every missing screen (`/api/filters/*`,
  `/api/cv/*` incl. `item`, `add`, `mirror/retry`, `/api/settings`, `/api/decisions/*/undo`,
  `/api/saved`, `/api/jobs/{id}`): the web mostly adds pages and scripts, few new endpoints.
- `web/strings.py` already holds every word in `strings/en.toml` (490 lines) and says
  "Hungarian later is a second file, same keys"; `static/strings.js` gets the `[js]` table.
  But `LANGUAGE = "en"` is one global: the choice has to become per request.
- The end-to-end tests run only Chromium (`.github/workflows/ci.yml`).

## Approaches

- **A. Extend the existing web app screen by screen (chosen by the author).** Same
  FastAPI + Jinja + plain JS, adding the missing pages and scripts on top of the JSON API
  Android already uses. No new tooling, every step ships and can be tried on its own.
  Trade-off: full page loads, so motion is less smooth than on Android; cross-document
  View Transitions (Safari 18.2+) cover the "grow out of the icon" moves.
- B. Rewrite the front end as a single-page app (React/Svelte) on the JSON API: smoother,
  built like the Android app, but a new build step and language, and nothing new for
  testers until the rewrite is done. Not chosen.
- C. Compose Multiplatform for web, sharing the Android screens: experimental, heavy,
  needs recent Safari. Ruled out.

## The design

### Part 0: the login check (the author, before building)

Share the Asus with one tester (Tailscale machine sharing, not the whole tailnet) and check
that `Tailscale-User-Login` arrives for a shared-in user. If it doesn't, stop and rethink
the login before any other part.

### Part 1: the daily Claude limit per account

- Every `ai_requests` kind a person can start (`cv_import`, `cv_translate`, `cv_tailor`,
  hand-added job reading, the filters draft) counts against their account's day.
- Past the limit the worker refuses the account's requests (as it does for the monthly
  cap), with a clear catalogue message; the web and the Android app already show a
  refused request's message. *(Changed in the plan, `docs/plan-daily-limit.md`: first
  written as an HTTP 429 at queue time; the worker check also covers mirrors and needs no
  Android change.)*
- The limit is per account, set with the CLI (`job-finder account limit ...`), with a
  default for new accounts. The author's own account can be set high.
- *(Builder check, Claude's call)* **CV mirrors count too** (every master-CV edit queues a
  `cv_mirror`, and Retry re-sends). Past the limit, the edit is still saved and its mirror
  waits until the next day (the existing unsent-mirror retry picks it up); the page says so.
- *(Claude's call)* Only requests that reached Claude count; refused and failed ones don't.
- *(Claude's call)* The global `ai_monthly_cap_usd` (config, $5 today) stays as the safety
  net above all accounts; when it is the one that stops a request, its message wins. With
  testers it will need raising: the author sets it in `.env` on the Asus.
- *(Claude's call)* No Android release in Part 1: the author's account is set high and
  testers use the web. The Android app shows the 429 text properly in Part 6.
- The daily collect/enrich of ads is not per account and is not limited here.

### Part 2: Hungarian and English (web + JSON API)

- `strings/hu.toml` with exactly the same keys as `en.toml` (a test enforces it, plurals
  included).
- A per-account `language` setting (`hu` | `en`, migration), read and written through
  `/api/settings` like `pay_period`; a switch on the web's Settings and on Me.
- The language is chosen per request (a context variable set by the login middleware), so
  `t()`/`tn()`, the templates, `#jf-strings` and the API's server-built labels (CV section
  views, ad age, salary words, worker problems shown to the user) all follow the account.
- Dates and numbers follow the language where the app formats them.
- *(Builder check, Claude's call)* Pages with no account behind them (`offline.html`,
  the "unknown login" refusal) say their few lines in both languages, Hungarian first.
  The manifest has one name for everyone: "Job Finder", the same in both.

### Part 3: the missing screens (each one a plan step, Android as the reference)

The gaps, in the order to build them:

1. **Settings page** (pay period, language), linked from Me, as the Android Settings.
   *(The author's ask, 2026-11-17)* **No automatic CV for new accounts:** `account add`
   sets `cv_after_like` off (the column's default stays 1, so existing accounts keep theirs),
   as it sets `hu`. Saving a job then costs nothing; "Make CV" stays one tap away. The
   switch (on Me today) moves to Settings or stays linked from it.
2. **Filters as a form**: the five sections the Android app has (Where, Job types, My level,
   Languages, Hide titles), the CV-filled draft and its confirm, job types added/removed
   (`/api/filters/form`, `/confirm`, `/families`). Replaces the read-only page.
3. **Saved split into Saved and Applied**, a permanent Undo on the Feed card, a short undo
   message, and a **detail view from Saved** (as Android).
4. **The master CV, one language at a time**: the EN | HU switch, short fold-out sections,
   a visible ✎ Edit opening an item on its own page, + Add, the mirror and its retry (as
   Android step 15). The tailored CV page follows the same pattern.
5. **Anything else the builder finds** comparing each Android screen with its web page
   (the plan lists them; nothing new is invented).

### Part 3b: My searches (web, then Android)

- Searches already belong to a profile (`db/searches.py`, `profile_id`); today only the
  CLI adds them. A My searches screen (linked from Me and from the empty Feed) lists the
  account's searches; + Add takes a keyword (and pages), ✕ removes one. New JSON
  endpoints, same login/CSRF rules; the collector picks them up at the next 07:00 run.
- **profession.hu for everyone (the author's choice, 2026-11-17).** Its ÁSZF VI.1 forbids
  scraping; the author accepts the larger risk (the likeliest cost: the Asus gets blocked,
  which also stops the author's own feed). Kept small: *(Claude's call, the plan
  confirms the numbers)* at most 5 searches per account, at most 2 pages each, the same
  keyword shared by two accounts fetched once, `PoliteFetcher` spacing unchanged, the
  honest `USER_AGENT` unchanged. `CLAUDE.md`'s profession.hu rule is updated to say so.
- **Cost:** ads are read once for everyone, so their Haiku cost can't be split per
  account fairly. The search caps above bound it; the morning cost message already shows
  the day's spend. *(Claude's call)* The plan checks whether `ai_monthly_cap_usd` covers
  enrich too, and adds a cap on new ads read per run if it doesn't.
- A new search shows "first jobs tomorrow morning" (no fetch from the web app: the web
  never imports `pipeline`).

### Part 3c: reading ads in any field

Roadmap §8 "Not tech-specific" items 1 and 2, as their own prompt plan: examples from
several fields (or none) in `extract/ai.py`, "skills, tools, methods" in `facts.py`, a
qualifications/licences fact; bump `PROMPT_VERSION`, re-read, `local/fact_checks.py` plus
new checks for non-IT ads. Item 3 (example profile) is covered by the Filters form filled
from the CV. Done before the first tester outside IT.

### Part 4: iOS Safari

- **Tests:** Playwright WebKit with an iPhone device profile runs the end-to-end tests
  beside Chromium, in CI and locally.
- **Known iOS traps to handle and test:** inputs at ≥ 16 px (no zoom on focus); safe-area
  insets in standalone mode (`viewport-fit=cover`, `env(safe-area-inset-*)`); `dvh` instead of
  `vh`; the card drag doesn't start at the screen's left edge (the swipe-back zone);
  PDFs open so the standalone app can return (a new tab / download, not in-place);
  file pickers for the CV PDF and photo; the apple-touch-icon, status bar style and
  launch title for Add to Home Screen.
- **Motion where Safari allows it:** cross-document View Transitions for Saved and Me
  growing out of their icon, the card behind growing during a drag, list items easing in.
  Without support it just navigates (no broken state).
- **A real iPhone check** with one tester at the end of each part that changes screens.

### Part 5: tester setup

A short guide (`docs/testers.md`, Hungarian and English): the author's steps (share the
Asus, `job-finder account login`, set the limit) and the tester's (Tailscale app, open the
address, Share → Add to Home Screen, Settings → language, fill Filters first). The real
address stays out of the repo (`<tailnet>`).

### Part 6: Android HU/EN

`values-hu/strings.xml` (211 strings), a language choice in Settings using Android's
per-app language (`locales_config`, `AppCompatDelegate`/`LocaleManager`), saved to the
account through `/api/settings` so the server's labels match; the 429 limit message shown
properly; the My searches screen. Its own Android step plan(s).

## Order and plans

Part 0 → 1 → 2 → 3 (one plan per gap, deployed and checked one at a time, WebKit tests
from the first one, so Part 4's test setup lands with Part 1 or 2) → 3b → 3c → 5 → 6.
Testers in IT can start after 3b; testers in other fields after 3c. The baseline profile
(roadmap §8 item 12) is a separate small design, any time.

## Left to the builder

- Exact names, migration numbers, the context-variable mechanism for the language.
- The default daily limit's unit (requests or dollars, from `worker_spend_usd()`'s data)
  and value; marked for the author to confirm in the Part 1 plan.
- Default language for a new account (proposal: Hungarian; the author's own stays English).
- How each Android screen is matched on the web (layout from the existing tokens in
  `app.css`; Android is the reference for behaviour, not pixel copies).
