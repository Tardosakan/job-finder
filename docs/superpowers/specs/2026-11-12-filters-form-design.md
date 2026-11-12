# Filters as a form, set by each person: design

Roadmap §8, priority item 4 (the design pass's "filter settings screen") and 9d (a draft
profile from the CV), narrowed to what the author agreed in chat on 2026-11-12. Mockups:
`.superpowers/brainstorm/118966-1794446669/content/filters-layout-v7.html` (git-ignored;
the final one is version 7).

## Why

Every account already has its own preferences, but only the job types can be changed in the
app (Android step 14). Everything else is set by writing TOML and running
`job-finder --account <name> prefs import` on the Asus. Another person using the app can't
do that. The author wants each person to set their own filters on the phone, without code
or a terminal, and a new person to start from what their CV already says.

"Filters" (the app's word) and "preferences" (the code's word) are the same thing: editing
a filter edits that account's preferences.

## What the author decided

### The screen: one fixed form, five sections

The same sections for everyone; each person fills in their own values. In this order:

1. **Where:** towns and counties as chips (✕ removes, "+ add" adds), and a "Remote is OK"
   switch. Jobs outside them are hidden. A person in Debrecen types Debrecen (or picks
   Hajdú-Bihar); they don't switch off someone else's Budapest rule.
2. **Job types:** chips, as step 14 has now.
3. **My level:** one choice of **Entry · Junior · Medior · Senior** (one naming scale; not
   "Experienced"). Jobs that fit the level move up. When **Entry or Junior** is picked, the
   section also shows **"Hide jobs that ask for N+ years of experience"** with a number the
   person sets; for Medior and Senior that line isn't shown.
4. **Languages I speak:** chips. A job that requires another language is hidden; one that
   only mentions another language moves down (today's two language rules, one setting).
5. **Hide titles with:** words as chips. This one list also covers student jobs
   (diákmunka, gyakornok…) and the wrong-field words (raktár, könyvel…).

Not on the screen, on purpose:

- **Skills** come from the master CV (the author: they are already there; a second list
  would be a duplicate).
- **Education** comes from the master CV: a job that requires more than the CV shows moves
  down. Not editable.
- **Salary shown** (moves up) and **old ads** (move down by age) are the same for everyone.
- **The points** (+6, −8, −3 …): the app's, never shown as numbers to set.

### A new profile

- Starts with **no filters at all**: the same five sections, every box empty, nothing
  picked. The feed shows every job until something is set.
- **After the CV is approved, the app fills in the form from the CV** with a "Filled in
  from your CV. Check each part and change what's wrong." banner and a **"Looks right"**
  button. The person checks, fixes, and taps "Looks right"; then the banner goes and the
  same five sections stay.

## Goals

- Each person sets all their filters in the Android app; nobody needs the Asus terminal for
  it.
- A new person gets a working filter set from their CV with a few taps.
- The author's own feed ranks the same after the switch as before it, except for the
  decided changes: the developer rule is gone, and skills and education come from the CV.

## Non-goals

- Making a new *kind* of filter in the app (mockup B, the free rule list, was turned down).
- Setting points or weights in the app.
- Editing on the web: the web Filters page stays read-only (roadmap §8 item 5.1, no
  web-only polish).
- Changing what is collected (saved searches, alerts, boards): filters only rank and hide.

## Anti-goals

- A filter one person sets changing another person's feed.
- Anything field-specific in code: job types, places, title words and languages are the
  person's own words (`docs/roadmap.md` § "Not tech-specific"). The level scale is generic.
- A CV fill-in that silently overwrites what the person already set.

## Constraints (from the project rules)

- The web app never imports `cv.ai` or the other AI modules; reading the CV with AI goes
  through an `ai_requests` row that `job-finder worker` acts on (CLAUDE.md "Rules").
- Every request is checked against its `Tailscale-User-Login`; POSTs are JSON and not
  cross-site; GETs open the DB `query_only`.
- A schema change is a new numbered migration; only the CLI migrates.
- Changing which job types exist already triggers a re-read at the next morning run
  (`prompt_version_for()`, step 14); the same must keep working.
- The app is built together with the author: functions marked "your function" in the plan
  are theirs.

## My calls (Claude's, for the author to check)

- **Each change saves at once,** as job types do in step 14; no Save button.
- **The form is stored as preferences rows** in the existing table, one or more per
  section, so the ranker, reason lines, `prefs_fingerprint()` and the swipe snapshots keep
  working unchanged. The fixed rules (salary, old ads, education and skills from the CV)
  are added the same way, not editable through the form.
- **The author's current rules are converted once** into the form's shape, keeping the
  current weights, so their feed does not jump. Checked on the Asus 2026-11-12: there is
  one account (`default`, the author's), so that is the only conversion. It already has
  an approved CV and converted rules, so it skips the fill-in and starts as confirmed.
  Every later account starts empty.
- **The CV fill-in runs once,** when a CV is first approved and the form is still empty.
  A later CV change doesn't touch filters already set (anti-goal above).
- **"Hide titles with" looks in the title and the job categories,** as today's
  wrong-field rule does.
- **The AI-read "student job" rule goes:** student jobs are caught by title words only.
  The author accepted that a student job whose title doesn't say so may get through.
- **An account counts for the collector's card check only after "Looks right".**
  `hidden_for_everyone()` skips a card's ad fetch when every account's card rules hide
  it. An empty or unconfirmed account would otherwise make every card get fetched and
  read (more Haiku cost, more load on the sites). So the account needs a stored filter
  state (empty / filled from the CV / confirmed), not only a banner flag. Until it
  confirms, its feed may show thin cards for jobs everyone else hides.
- **Loosening a filter re-reads at the next morning run,** as a job-type change does now.
  Removing a title word or adding a town brings back jobs that card rules hid without a
  fetch; the next run fetches and reads them. No read happens on save.
- **Skills and education are read live from the approved CV,** not copied into
  preferences rows when the form is saved, so a CV edit shows up in the ranking without a
  form change. Their reason lines and the swipe snapshot work as for any other rule. With
  no approved CV there is no skill rule and no education rule.
- **Because of that, the author's feed shifts a little:** the CV's skill names (e.g.
  "Active Directory") replace today's hand-written stems (`hálózat*` and its `unless`
  list). The "ranks the same" goal covers everything except this, the developer rule and
  education.
- **`job-finder prefs import`** stays for the CLI but must produce the same shape the form
  edits, or be refused for accounts using the form; the builder picks which.

## Left to the builder

- What exactly "fits the level" means for each of Entry, Junior, Medior and Senior, from
  the facts Haiku reads today (`entry_level_ok`, `min_years_experience`, the title).
- How the CV's education entries (free text) map to none / secondary / vocational / degree.
- How the fill-in picks the level (e.g. from years of experience in the CV), the job types
  (an AI suggestion through the worker), the town's county (`geo.py`'s town table) and the
  starting title words.
- The JSON API shape for reading and saving each section.
- How the screen looks in detail; it follows the app's current style.
