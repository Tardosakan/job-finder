# Android step 18: add a job in the app — design

2026-11-13. The app side of "Add a job by hand"
(`2026-11-13-add-job-by-hand-design.md`; server + web done, `docs/plan-add-job.md`).

## Why

The same reason as the web: a job found outside the app (LinkedIn, a company site) only
needs a tailored CV. On the phone the ad is copied in another app, so pasting it straight
into the job-finder app is the natural path.

## Goals

- Saved's top bar: a filled pill **"＋ Add job"** where the Me icon was. It opens the
  Add form. (Saved keeps its run status line; only the Me icon's dot goes.)
- **Filters' top bar: the Me icon goes**, nothing in its place. Me stays on the Feed only
  (with its problem dot); Saved and Filters are one Back away from it.
- **The Add form**, its own screen: ✕ and "Add a job" on the left, **Save** on the right;
  the intro line; a big "The ad" box; under it a **Paste** button (fills the box from the
  clipboard) and a character count; a "Link (optional)" field. Save sends
  `POST /api/added` and goes back to Saved, which loads again with the new job on top.
  The server's 422 texts show under the box. Under the box, while typing: the count, or
  the web's "Under 600 characters: too short for a CV, but it's saved." for a short paste.
- **An added job's Saved row:** an "Added" tag before the meta, "Added job" while it has
  no title; "Reading the ad…" while it is read (`reading` queued/working, polled like a
  CV being made); "Couldn't read the ad" with **Try again** (`/read`) when it failed.
- **A ⋮ menu on the added row** (picked: A): **Edit** (a dialog: Job title, Company;
  `/heading`) and **Remove** (a confirm dialog with the web's wording; `/remove`). Remove
  is not offered for an applied job (the server refuses it, 409).
- **A tap on an added row opens its detail** (`/api/jobs/{posting_id}` already answers
  for added jobs), without the swipe bar (`canDecide = false`); "Open ad" only when it has
  a link. Found jobs still open the ad in the browser.

## Non-goals

- Server changes: the routes and `/api/saved`'s `added` and `reading` exist.
- Android's share sheet (share-to-app was dropped), editing the facts, a duplicate check.

## Anti-goals

- An older server breaks Saved: `added` and `reading` get defaults in the DTO.
- A tap on Save twice adds the job twice (Save waits, disabled, while it sends).
- Remove without asking.

## Approaches (for Edit / Remove / Try again)

- **A. On the Saved row, a ⋮ menu** (like the web). Small; the detail screen is reused
  as is. **Picked by the author.**
- B. On the detail screen: matches the spec's wording, but the detail screen needs a
  second mode (Saved instead of Feed). More work.

The add button's look: four were shown (filled pill, outlined pill, plain text, icon with a
label under it); the author picked the **filled pill**.

## Calls made by Claude (to check)

- The Paste button reads the clipboard only when tapped (Android shows its own
  "pasted from" toast; no clipboard access at any other time).
- English only: the app has no Hungarian strings yet (`res/values` only).
- The short warning shows on the form while typing, not as a snackbar on Saved afterwards
  (seen before saving, and Saved needs no message passed back).
- No length cap in the box itself; the server's 30,000-character refusal shows as an error.
- The Add form keeps the typed text when the phone turns (saved state).
- Try again sits on the row (not in the ⋮ menu), as "Make CV"'s Try again does.

## Left to the plan

The new nav key, the ViewModel and its tests, strings (English), the DTO and model
fields, the "your function" pieces, and the phone check.
