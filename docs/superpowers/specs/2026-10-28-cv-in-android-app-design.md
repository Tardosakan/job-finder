# The CV in the Android app (part 4) — Design

Part 4 of `2026-10-27-accounts-and-cv-design.md` ("The phone"), plus the author's list of
fixes from using the CV in the web app (2026-10-28). Written 2026-10-28.

## Why

The master CV, the photo and the tailored CVs work today, but only in the web app (9b–9d).
The Android app (`docs/plan-android-app.md`) is the phone app the author actually uses,
and applying happens on the phone. Part 4 moves the CV work into the app, so the whole
flow fits in one place: like a job → get a "CV ready" notification → check and approve
it → pick the PDF from Android's file picker on the job site → mark applied.

Using the web version showed what feels wrong. Those fixes are built into the new app
screens rather than patched into the web pages.

## Goals

The spec's part 4 (without the cover letter, see Non-goals):

1. **Master CV in the app:** upload the PDF, review it, edit fields, approve, in both
   languages, using the existing JSON API (`/api/cv…`).
2. **Check screen for a tailored CV:** the changes against the master CV highlighted
   (🟡 to confirm, 🔴 blocking), inline edit, confirm, approve, using the existing
   `/api/tailored…` API. "Make CV" on a saved job when the auto-CV setting is off.
3. **Notification** when a document is ready, failed, or was refused by the cost cap.
4. **Documents provider:** Job Finder shows up in Android's file picker and lists the
   approved CV of each job waiting to be applied to, named "Company – Role". The file is
   fetched from the Asus when picked; the app keeps no lasting copy. A job marked applied
   leaves the picker.
5. "Open ad" opens the ad in the browser, as today.

The author's fixes (2026-10-28):

6. **Photo with a crop step.** After picking a picture: move it with a drag and zoom
   with a pinch inside a round frame, then save. What is inside the circle is what goes
   on the CV.
7. **Master CV in sections.** One section at a time (Contact, Summary, Experience,
   Education, Skills, Languages, Projects, Qualifications) instead of one long page.
   Each closed section shows a short line (e.g. "3 jobs") and a mark when it holds a
   field the AI was unsure of.
8. **Back goes where you came from.** Leaving the master CV (or the photo, or any CV
   screen) returns to Me, not the Feed. A check screen opened from Saved returns to
   Saved.
9. **One back animation everywhere.** Today some screens slide back and some jump. Every
   screen, old and new, uses the same open and back transitions, the back gesture too.
10. **No score in the app.** The score number goes from the Saved rows, the Feed's cards
    and the job detail. It is internal: ranking and the CLI reports still use it, and the
    API still sends it.
11. **Saved has room to breathe.** With the score gone, the CV state is a small icon in
    the row's corner (making / ready to check / approved / failed) instead of a line of
    text, so the "Mark applied" and CV buttons are easy to see and tap.
12. **CV headline = the job you're applying for.** Today the line under the name on a
    tailored CV is the title of the newest job in the master CV
    (`src/job_finder/cv/render.py:100`), so the CV opens with the old job. It becomes
    the ad's job title, shortened (no "(m/f/d)", no city or "hybrid" tail). With no ad
    title, it falls back to the newest job's title, as today. This is a server change,
    so the web's tailored CVs get it too.

## Non-goals

- **The cover letter** and "Copy cover letter": later (`docs/roadmap.md` §8).
- Part 5 (the "you applied" email, clean-up on applied).
- Updating the master CV in plain words ("add my honeypot project").
- Changing the web app's pages. They keep working as they are (score, layout and all);
  the author uses the app. *(Claude's call: the web is the fallback, not worth polishing
  twice.)*
- Push over the network (FCM or a server that calls the phone): the phone asks.
- A Play Store release.

## Anti-goals (a failure even if it works)

- A CV file, or the master CV, left on the phone's storage after it has been used.
- The ad's title, put in by code, tripping the 🔴 fact check, or the AI being asked to
  invent a headline. The headline is put in by code, outside the AI's words, so the fact
  check never sees it as a claim of a job held.
- The score coming back in another corner of the app.
- Real CVs, photos or ads in either repo (the app's tests use made-up ones).
- A screen where back leaves the app or lands somewhere unexpected.

## Constraints

- Everything in this repo's `CLAUDE.md` and in `docs/plan-android-app.md`: Kotlin +
  Compose, Navigation 3, Hilt, Retrofit; the server address from settings; the
  tailnet name in neither repo; the author's learning style (plain words, one new idea
  per step, compared to C#, "your function" parts for the author).
- The web app's rules hold for every call the app makes: login header, JSON POSTs,
  CSRF, the import ban. All CV work still goes through `ai_requests` and the worker.
- **The photo endpoint stays as it is:** `POST /api/me/photo`, a base64 JPEG or PNG of
  at most 1 MB. The app crops and shrinks before sending, as `photo.js` does.
- The PDF comes from `GET /cv/tailored/{id}/pdf` when the picker opens it.

## Decided by the author

- The seven fixes above (items 6–12), as played back in chat on 2026-10-28.
- Headline: the title of the job applied for, "if that's proper". It is: a target
  title under the name is common CV practice and reads as "what I'm applying for".
- The score is hidden from users (also the earlier spec's "Decided" list).
- Applying happens on the phone, with no download step; files fetched when picked.

## Left to the builder (with Claude's calls marked)

- **Order of steps** *(Claude's call)*, each with its own plan
  (`docs/plan-android-step-12…`):
  1. server: the headline (item 12);
  2. app: one transition everywhere, no score, the Saved row's CV icon (items 9–11);
  3. app: master CV read, sections, edit, approve, upload (items 1, 7, 8);
  4. app: the photo with its crop step (item 6);
  5. app: the tailored CV's check screen and "Make CV" (item 2);
  6. app: the notification (item 3);
  7. app: the documents provider (item 4).
- **How the phone hears a CV is ready** *(Claude's call)*: polling, with WorkManager
  every 15 minutes (Android's shortest) plus a check when the app opens. No server
  change if the existing `/api/tailored` states are enough.
- **The crop control:** hand-made with Compose gestures, or a small library. The author
  learns more from hand-made; prefer it unless it gets long.
- **Shortening the ad title:** which tails get cut ("(m/f/d)", "(f/m/x)", "- Budapest",
  "| hybrid"…), and a length cap. A good "your function" for the author: small string
  rules, easy to test.
- **The Saved row's icons** and their meaning in a content description.
- **Which "your function" parts** each step gives the author.
- **The transition itself** (slide or fade), as long as it is one for every screen.

Settled after the builder check *(all Claude's calls)*:

- **The picker's file:** some upload pages need a real file with a known size, and a pipe
  fails there. So the provider downloads the PDF into the app's private cache when it is
  opened, and deletes it the moment the reader closes it. Any leftovers are wiped
  whenever the app or the provider starts. The list of names is not kept: with the Asus
  out of reach, the picker shows nothing.
- **The headline is worked out when the PDF is drawn** (no new column, not editable).
  New drafts get it; CVs already approved stay as they are.
- **Notifications:** a tailored CV ready to check, failed, or refused by the cap; and
  the master CV read (or failed). Not the redraw after Approve. A tap opens that CV's
  check screen (back → Saved) or the master CV (back → Me).
- **The section layout is shared:** the tailored CV's check screen opens one section at
  a time too, with the 🟡/🔴 marks on the closed sections. One set of section parts is
  built in step 3 and reused in step 5.
- **One plan, one run** (the author, 2026-10-28): all seven steps go in one plan
  (`docs/plan-android-step-12.md`), built in one go. Claude writes all of it, the
  "your function" parts included, unless the author picks some.
