# Plan: one-tap apply

Goal: cut the time from "CV ready" to "applied" to under a minute, so I can send as many
applications as possible. Written 2026-12-14; built the same day (see "As built").

**The rule stays:** the app never sends an application (`docs/roadmap.md` §1). It opens
the right place with everything ready; I do the last tap (Send, Submit). No logging into
job sites, no filling in forms by itself, no messages sent in my name.

## How it works

Every liked job with an approved CV gets an **Apply** button. The app picks one of three
routes for that job:

| Route | When | What Apply does |
|---|---|---|
| **Email** | the ad gives an address to send the CV to | Gmail opens with the address, subject, a short message and the CV attached; I tap Send |
| **Quick apply** | the apply link is profession.hu (or LinkedIn Easy Apply) | the CV is saved to Downloads as `CV_<Company>_<Job>.pdf` (first in "Recent"), then the apply page opens |
| **Form** | the link goes to the company's own system (Workday, Greenhouse, Lever, Teamtailor, Workable, a career page) | the apply page opens, and the app shows the **apply kit** |

- **Not sure:** Form, because it works for every job.
- **Picked wrong:** I can switch the route on the job by hand. The choice is stored and
  kept.

**The apply kit:** download the CV, plus copy buttons for name, email, phone, LinkedIn,
place, expected salary, earliest start, and the short "why this job" text.

**Marking applied:**
- Quick apply on profession.hu: its confirmation email already marks the job applied
  (`docs/plan-phase-9e-applied-email.md`).
- Email and Form: back in the app, it asks **"Did you apply?"**; Yes marks it applied (the
  existing `/api/decisions/{id}/applied`, which keeps the exact CV sent).

**The apply queue:** one screen with every liked job whose CV is approved and not yet
applied, quickest first: Email, then Quick apply, then Form. Apply, back, next.

## Pieces

1. **Where to apply, stored per job.** First check what we already keep: the ad page URL
   is stored, the apply link inside the ad mostly isn't. Add (a migration) the apply URL
   and the apply email when an adapter or the ad text gives them:
   - profession.hu: the ad page's apply button link;
   - Greenhouse, Lever, Workable, Teamtailor: their public data has the apply URL;
   - email alerts: the link in the email;
   - any ad text: an email address next to words like "send your CV" / "önéletrajzát
     küldje". If plain text matching isn't enough, the AI ad reader gets one more field
     (`apply_email`). That changes the extraction prompt: bump `PROMPT_VERSION`, re-read,
     run `local/fact_checks.py`, add a check.
2. **`apply_route()`: your function.** From the stored apply URL, the apply email and
   my manual choice, it returns `"email"`, `"quick"` or `"form"`. Prepared for you: the
   signature, the docstring and the tests (profession link → quick, an email only →
   email, a `myworkdayjobs.com` link → form, nothing known → form, a manual choice wins).
3. **My apply details** in Settings, filled once: expected salary (with the pay basis
   that already exists), earliest start, LinkedIn (from the contact links), and an
   optional sign-off line. Stored per account (a migration).
4. **"Why this job" text:** 2–3 sentences in the ad's language, written in the same call
   as the tailored CV (one more field in the tailor schema, so no extra cost; on the
   subscription it's free anyway). It follows the prompt's truthfulness rules and is
   checked like the CV. Bump `CV_TAILOR_VERSION`. It's the start of the cover letter from
   roadmap §10, not the whole letter.
5. **Android app** (`job-finder-android`):
   - Email: an `ACTION_SEND` intent to Gmail with `EXTRA_EMAIL`, `EXTRA_SUBJECT`,
     `EXTRA_TEXT` and the PDF through a `FileProvider` (`EXTRA_STREAM`).
   - Quick apply: save the PDF to Downloads (`MediaStore`), then open the link.
   - Form: open the link in a Custom Tab, with the apply kit as a bottom sheet.
   - "Did you apply?" when the app comes back to the front after an Apply.
   - The apply queue screen.
6. **Web app** (iPhone parity): the same buttons. Email can't attach a file from a web
   page (`mailto:` has no attachments), so it downloads the CV and then opens `mailto:`
   with the address, subject and text filled in; I attach the file myself.

## Order

1. Pieces 1 and 2: where to apply, and the route. Visible as an icon on the job.
2. Email apply and the apply queue, which save the most time.
3. The apply kit and my apply details (pieces 3 and 5 for Form).
4. The "why this job" text (piece 4).
5. Web app parity (piece 6).

Each step goes through the five checks, gets deployed to the Asus, and is checked on the
phone before the next one.

## Not in this plan

- Filling in employer forms automatically, logging in to job sites, or sending emails
  by itself (the rule above).
- A full cover letter (roadmap §10, later).
- Follow-up reminders and application stages (roadmap §11).

## As built (2026-12-14)

- **Server:** `apply.py` (`apply_email()`, `apply_route()`, `email_draft()`,
  `queue_order()`), `web/apply.py` (the kit), migration 23 (`decisions.apply_route`,
  `profiles.apply_salary|apply_start|apply_sign_off`). `apply_route()` was written by
  Claude this time (asked to build without interruptions), not as "your function".
- **Where to apply** needed no new stored link: every source's posting URL already is
  the page to apply on (profession.hu's ad page has its Apply button; the ATS boards'
  URLs are their apply pages). The apply email comes from plain text matching over the
  ad text, so the extraction prompt is unchanged.
- **"Why this job"** is `why` in the tailor answer (`cv-tailor-v15`); not on the PDF and
  not in the CV checks (the check screen doesn't show it). Previewed with
  `local/preview_cv.py --free` on two jobs: two or three true sentences from the master
  CV, then what the person wants to do in the job.
- **Web:** Saved's main button for an approved CV is Apply (`/apply/{id}`); Mark applied
  stays under ⋮; To apply is ordered by `queue_order()`. Email opens `mailto:` with the
  text, and the CV is downloaded and attached by hand (a web page can't attach a file).
  Settings has the Apply details form. No new icons (the font subset is unchanged).
- **Android:** see the app repo's commit for the Apply screen, the intents and the queue.
