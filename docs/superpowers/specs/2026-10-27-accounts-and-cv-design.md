# Accounts, master CV and one-swipe applications — Design

Date: 2026-10-27 · Status: draft, from a brainstorm with the author · Replaces the order of
`docs/roadmap.md` §8 items 6–9 (profiles, master CV, tailored CV + cover letter, tracker)
where the two differ. Each part below gets its own plan (`docs/plan-*.md`) before any code.

## Why

The app works up to the swipe and stops there: liking a job leads nowhere. The headline
goal of the roadmap (§1) is still the point: **an application in a few minutes instead of
an hour.** The author applies **on the phone**, on profession.hu. Their pain with
profession.hu: it is not made for one-time CVs. A CV tailored to one ad should exist only
until that application is sent, and never pile up in Downloads or anywhere else.

## What the finished flow does

1. The author swipes right on a job.
2. If the account setting **"make CV after a like"** is on (the default), the worker makes a
   tailored CV and cover letter for that ad in the background. No button.
3. A phone notification says they are ready.
4. The check screen shows the changes against the master CV, highlighted. The author edits
   if needed and approves with one tap.
5. "Open ad" opens the ad in the browser. On profession.hu the author taps apply, then
   upload; Android's file picker lists **Job Finder** next to Downloads and Drive; inside
   it is the approved CV for that job. The cover letter is offered the same way, and can
   also be copied as text for a message box.
6. profession.hu's "you applied" email reaches the account's inbox. The collector run
   recognises it, marks the job applied and deletes the CV and cover letter **files**. The
   **text** of what was sent stays (for when the employer calls two weeks later).

Steps 1–5 work without step 6: the existing "Mark applied" stays as the manual way, and
does the same clean-up.

## Goals

- **Accounts:** one account = one person, with their own preferences/filters, master CV,
  feed, decisions, saved jobs, tailored documents and settings. Built for the author now;
  a second person later must not need a rewrite.
- **Master CV** from the author's existing PDF (text-based, any language).
- **Tailored CV + cover letter**, made automatically on a like, in the right language.
- **Applying on the phone with no download step** (Android documents provider).
- **Automatic "applied"** from the confirmation email, with clean-up.

## Non-goals (for now)

- **Collecting all fields into the DB** so the filter switches field instantly. Parked by
  the author: noted as the later path (collect broadly, store card data for everything,
  AI-read only what some account's filter wants). Cost from the author's own DB: about
  $0.0006 per AI read (4,000 tokens in, 400 out, Haiku), so all ~17,500 profession.hu ads
  would be ~$10 once. The obstacle is a lawful route to the ads, not cost.
- Several job routes inside one account (the roadmap's Technical vs GRC profiles and the
  `compare` report). **One set of preferences per account is enough** (the author). Another
  route means changing the filter.
- Sign-up, passwords, invitations. Other people are later.
- Applying on a PC.
- The rest of the tracker (interview stages, follow-ups, compare two jobs): phase 11, later.
- New sources (8c) and share-to-app (8d).
- **Hiding the score from users** (the author, for later): the points are the system's way
  to order jobs; users will see the order, not the numbers. Refining the scoring is later
  too.

## Anti-goals (a failure even if it works)

- **The app sends an application, logs into a job site, or messages an employer.** The
  author asked once for "apply automatically after a swipe" and chose the middle way:
  automatic documents, the author applies. The roadmap rule stands.
- **An invented fact reaches an employer:** any skill, tool, employer, date or
  qualification not in the master CV. The code post-check (roadmap §1) blocks approval.
- **Tailored files outlive the application** in Downloads, the app or the Asus.
- The web app gains network access or imports an AI module.
- One account sees another account's CV, decisions or documents.

## The five parts, in order

Each part needs the one before it. The author agreed to this order.

### 1. Accounts

- Today's data becomes the author's account: preferences, decisions, saved jobs, the
  `default` profile, saved searches, place rules and followed boards.
- **Who is who:** the `Tailscale-User-Login` header already identifies the person; it maps
  to an account. Today's single `ALLOWED_TAILSCALE_LOGIN` becomes a list of known logins.
  A second person gets their own Tailscale login (shared node) and their own account.
  No passwords. *(Claude's call, matching the roadmap's stage B note.)*
- **Collect once, rank per account.** The morning run collects for the union of all
  accounts' searches and followed boards; each account's feed is ranked by its own
  preferences (roadmap §5 already planned this). When an account changes its filter, the
  next morning's run collects for it.
- **What a second account's feed holds** *(Claude's call)*: every collected posting,
  ranked by that account's own preferences and place rules (no "found by" table yet).
- **Filters** come from the config file per account for now; editing them in the app
  stays its own item in roadmap §8 *(Claude's call)*.
- **Schema:** the code already has `profiles` with `profile_id` on preferences, decisions
  and searches. Whether "account" is the existing `profiles` row with a login, or a new
  `users` table above one profile each, is the builder's choice; the roadmap's
  `users → profiles` shape keeps a later "several routes per person" open.
- **Settings per account:** "make CV after a like" (on by default), the account's alerts
  inbox (part 5).

### 2. Master CV and the worker

- **The worker** (roadmap §3.5, as planned): a separate systemd unit that picks up request
  rows, calls Claude, stores the result. The web app only writes request rows (JSON POST,
  same CSRF rules) and stays offline. Monthly **cost cap** in the config; above it the
  worker refuses and the phone says so.
- **Upload:** the author uploads the PDF from the phone. It must be text-based; a scanned
  PDF is refused with a plain message.
- **Reading it:** the worker turns it into a structured master CV (contact, goal,
  experience newest first, education, skills with their level, languages, projects,
  qualifications). The AI marks fields it is unsure of; code checks add more (dates that
  don't add up, empty fields most CVs have). This master CV is **the facts** every later
  check compares against, so it comes first (the author's order: a good profile of the
  user, then the boundaries, then the field's form, then the CV).
- **Contact details** *(Claude's call)*: this first read may see them once, since they are
  part of the PDF's text. Code stores them in their own fields; no later AI call gets them.
- **Two languages** (roadmap 9c, as planned): the master CV is approved once in Hungarian
  and once in English; the second is generated and skimmed once. Each tailored CV starts
  from the one in its language, so the fact check compares like with like.
- **Review once:** the check screen shows everything, highlights only the unsure fields.
- **Updates in plain words** ("add my honeypot project"): the AI proposes the change, the
  author approves it. *(Roadmap 9c; may be its own small step after the first version.)*
- **The uploaded PDF is deleted** once the master CV is approved. *(Claude's call: the
  structured version replaces it; nothing else needs the file.)*
- Not in this part: the draft profile from the CV and suggested alerts (roadmap 9d, 9e).

### 3. Tailored CV + cover letter

- **Trigger:** a like, when the account setting is on; otherwise a "Make CV" button on a
  saved job. Undoing the like before it's done cancels the request; undoing after deletes
  the documents.
- **Liked but never applied** *(Claude's call)*: the files are deleted when the ad closes
  (or is unseen) or 30 days after they were made, whichever comes first. Nothing is kept,
  since nothing was sent.
- **Enough ad text first:** before anything is made, code checks the ad text: a minimum
  length, and it must say what the job's tasks and requirements are. If it fails, nothing
  is made and the phone says why. *The author's choice for where the full text comes
  from:* **the profession.hu scraper stays on** (option C), so profession jobs have their
  ad page; job boards carry the full text anyway. This ties part 3 to the 8a step 3
  decision: if the scraper is ever turned off, profession jobs from alerts will fail this
  check until share-to-app (8d) can supply the text.
- **Language:** the language the ad asks for ("send your CV in English"); otherwise the
  ad's own language.
- **Purpose: get the author hired.** Within the boundaries below, the AI sells as hard as
  it honestly can: the best matches first, the strongest true wording. Not cautious or
  bland.
- **Formal.** A formal, professional tone, measured against good CVs in that field. No
  casual language, jokes or emoji.
- **Boundaries: three zones** (from the brainstorm and web research: recruiters accept
  showing real experience in its best light; inflated skills and responsibilities are the
  lies they catch most, mostly in the interview; the test is "could you defend this line in
  an interview?"):
  - 🟢 **Allowed:** reorder; choose what to stress; leave out what's irrelevant; stronger
    verbs; the ad's own words for skills the author really has; a summary written for this
    job.
  - 🟡 **Allowed only when the author confirms it** (highlighted on the check screen):
    wording that raises a level ("helped with" → "managed"); a broader name for a skill
    ("Splunk basics" → "SIEM tools").
  - 🔴 **Blocked by code:** any skill, tool, employer, job title, date, degree,
    certificate or number not in the master CV; a skill level above the master CV's.
  - The code check compares the result with the master CV and flags **new concrete
    claims** (numbers, employers, tools, titles), not ordinary rewording: research and
    practice say a stricter diff flags everything and a looser one misses lies. An AI
    checking its own output doesn't count as a check.
- **The field's form:** most fields use the same short CV; medicine and research expect a
  longer one (licences, publications, clinical experience, conferences). A small set of
  **section sets per field** (IT, medical, finance, …) lives in config; the ad's field
  picks one. The layout is the same template.
- **Code rules every CV and letter must pass** (so the result doesn't rest on the AI alone):
  - the 🔴 check above;
  - the template fixes layout, section order and fonts; the AI writes only the words;
  - CV at most 2 pages (unless the field's section set says longer), letter at most about
    250 words;
  - a banned-phrase list the author can extend ("I am writing to express my interest…",
    "team player", "hardworking"…);
  - the whole text in the chosen language;
  - contact details inserted by code from the master CV;
  - dates in one format, newest first;
  - the letter names the ad's company and role (catches a letter meant for another job).
  A failed rule gets the AI one more try; failing again, the check screen shows what's
  wrong and approve stays off.
- **Cover letter rules** (roadmap §1): a few paragraphs, why this role, 2–3 concrete
  matches, a clear close, nothing not in the master CV.
- **Look:** one plain template designed once: single column, standard headings, no
  tables, icons or text boxes, a **text-based PDF** rendered on the Asus. (Common advice
  for Hungarian employers and ATS systems; not Europass.)
- **Check and approve:** the changes against the master CV highlighted (🟡 items to
  confirm, 🔴 items blocking), inline edit, one-tap approve. Only an approved document is
  offered for upload.

### 4. The phone

- **Notification** when a document is ready (or failed, or refused by the cost cap).
- **Check screen** for part 3, and the master CV review for part 2.
- **Documents provider:** Job Finder appears in Android's file picker and lists the
  approved CV and cover letter of each job waiting to be applied to, named so the right
  one is obvious (company + role). The files come from the Asus over Tailscale when
  picked; the app keeps no lasting copy. When a job is marked applied, its files leave the
  picker.
- **Copy cover letter** as text, for sites with a message box.
- "Open ad" opens the ad page in the browser, as today.

### 5. "You applied" email and clean-up

- The collector's email adapter recognises profession.hu's application confirmation and
  links it to the posting, then marks it applied. *Built as 9e
  (`docs/plan-phase-9e-applied-email.md`): the email has no ad id or link, so it is
  matched by title + company against the person's open likes; it is forwarded from the
  personal inbox by a Gmail filter.*
  Today such emails are skipped and left in the inbox (`b273413`); this adds a parser for
  one kind of them.
- **Clean-up on applied** (automatic or manual): delete the CV and cover letter **files**;
  keep the text of the CV and letter as sent, with the date, on the job.
- Each account has its own inbox for this, since each person applies with their own
  profession.hu account.

## Constraints

- All of `CLAUDE.md`'s rules: five checks before every commit, numbered migrations, only
  the CLI migrates, the web app's login/CSRF/`query_only` rules and its import ban,
  polite fetching, real ads and real CVs never in the repo.
- **Personal data:** the master CV, tailored documents and sent texts are personal data
  on the Asus: they live with the DB under `/srv/job-finder/data/`, with file modes 600
  (as the backup item in roadmap §8 asks for backups). The AI receives the CV content but
  not the contact details.
- The Android app is the author's learning project: their parts are marked "your
  function", one new idea per step, compared to C# (`docs/plan-android-app.md`).
- Cost stays low: Haiku-class models where enough; the cap holds.

## Decided by the author

- Build order: accounts → master CV + worker → tailored CV + letter → phone → applied email.
- An account is a **person**, with everything of their own; one set of preferences each.
- Documents are made **automatically after a like**; the author checks, approves and applies.
- The app never applies by itself.
- Language: the ad's, or the one the ad asks for. The starting CV can be any language; it
  is a PDF.
- Applying happens on the phone; no download step.
- After applying: files deleted, **sent text kept**.
- Collecting all fields: parked.
- The profession.hu scraper stays on, so liked profession jobs have their full ad text.
- CVs sell hard inside three zones (🟢 / 🟡 confirm / 🔴 blocked), formal in tone, with
  code rules on top of the AI; the order is profile → boundaries → field form → CV.
- The score is hidden from users later; refining it is later.
- Accounts start next, ahead of share-to-app and the design pass.

## Left to the builder

- The schema shape for accounts (see part 1).
- The master CV's exact structure, and the models and prompts for reading and tailoring.
- The PDF renderer and the template's exact look (within the rules above).
- How the phone hears that a document is ready (polling, or a push over Tailscale).
- Whether new screens are prototyped on the web first (the Android design's rule) or
  built in the app directly.
- What the confirmation email looks like and how to match it (needs a real example from
  the author's inbox; may be a different inbox than today's alerts-only one).
- The size of the cost cap.
