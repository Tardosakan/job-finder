# The morning notification — design

Date: 2026-11-12 · Roadmap §8 item 10 ("notifications and their settings"), first part.
Status: approved by the author 2026-11-12.

## Intent

A nudge on the phone each morning that the new jobs are in, so the author doesn't have to
open the app to check. It is the first notification of the "notifications" item; others
(e.g. "an email marked a job applied") come later and reuse what this builds.

## What the author decided

- **One notification a day, at 8:00**, an hour after the 07:00 collect.
- **Plain words**, no job details: "New jobs are in" / "Take a look". Tapping it opens
  the Feed.
- **Quiet when the run failed.**
- The author accepted these guesses (2026-11-12, "ok"): also quiet when the run found
  0 new jobs, when it hasn't finished, or when the Asus can't be reached; the "new" count
  is the run's whole count, not "new jobs that pass my filters" (fine for a first version).

## Goals, non-goals, anti-goals

- **Goal:** on a morning with new jobs, one notification shortly after 8:00.
- **Non-goals:** other kinds of notification, a count or job names in the text, push from
  the server, a per-account "new for you" count, the PWA (Android only).
- **Anti-goals (a failure even if it works):** more than one morning notification a day;
  a notification after a failed run, which would hide the failure behind good news; any
  new way into the phone from outside the tailnet (no Google push service).

## How it works

**Server (job-finder).** `RunOut` in `web/api.py` gets the run's **id** (`runs.id`)
and its **start as an ISO date-time**, beside the existing display `time`. `app.RunStatus`
carries them through. The app's `RunDto` adds them with defaults, so an older server
still parses. No migration (both come from the existing `runs` row).

**App (job-finder-android).** A new `MorningWatcher` (`work/`), a `CoroutineWorker` like
`CvWatcher`:

- Scheduled every 15 minutes while online (`CvWatcher.schedule`'s pattern, its own unique
  name), plus once when the app opens. Android may delay it, so "8:00" means "the first
  look after 8:00", usually within minutes.
- Each look: before 08:00 local time → nothing. Otherwise `GET /api/status`, and post the
  notification when the **decision rule** says so; then remember that run's id.
- **Decision rule** (one pure function, unit-tested, a "your function" candidate):
  notify when all hold:
  - the switch on Me is on;
  - it's 08:00 or later;
  - the run started **today** (local date);
  - level is `ok` or `warning` (a warning run still delivered jobs; `failed`, `going`,
    `stuck` → no);
  - `new > 0`;
  - this run's id isn't the one already announced, and nothing was announced today
    (a second, hand-started run the same day stays quiet).
- A look that can't reach the server or read the answer logs to `ErrorLog` and waits for
  the next look, like `CvWatcher`. A run checked late in the day (the phone was offline
  at 8) still notifies, once.
- Remembered in DataStore: the last announced run id and its date.

**Notification.** Its own channel, "Morning jobs" (`createCvChannel`'s pattern), so
Android's own settings can turn it off apart from the CV news. Fixed id (a newer one
replaces an older one). Tap: `MainActivity` with a new `EXTRA_OPEN` value, `OPEN_FEED` (beside `OPEN_SAVED` in `CvNews.kt`).
`Notifier.kt` grows a second entry point beside `notify(context, news)`; the permission
check stays the same (no permission → nothing, the app still works).

**Setting.** A **Morning notification** on/off switch on Me (`ChoiceSwitch`), default
on, kept in `SettingsRepository` (DataStore, the app only; the server doesn't need it).
The time is fixed at 8:00 for now.

## Constraints

- Server: the five checks; `web` stays offline and imports nothing new; the API change is
  additive (old app versions ignore the new fields).
- App: its usual checks (unit tests, spotless); the decision rule tested with fixed
  "now" values, never the real clock.
- Deploy order: server first (the app's new fields have defaults either way).

## Left to the builder

- Names (`MorningWatcher`, the DataStore keys, string ids), the exact words in HU/EN
  string resources, the small icon (reuse or a new vector).
- Whether `MorningWatcher` shares `CvWatcher`'s schedule call or has its own.

## Calls made in the design (not the author's)

- Polling every 15 minutes rather than one exact 8:00 alarm: survives the phone being
  offline or asleep at 8, and copies the pattern the app already has.
- Run id + ISO start on the server, rather than parsing "Today 07:00" in the app.
- A Me switch **and** its own Android channel; time fixed at 8:00.
- At most one per day, even if the collect is run again by hand.
