# Add a job by hand: design

2026-11-13. Replaces roadmap §8 item 3 / 8d (share-to-app), which the author dropped:
a shared link can't be read reliably (LinkedIn needs a login), and the only reason to
bring an outside job in is to make a CV for it.

## Why

The author sometimes finds a job outside the app (LinkedIn, a company site, a link from
someone). The only thing they want from the app for such a job is a **tailored CV**. Today
that is impossible: the CV maker works only on saved jobs the collector found.

Success: copy the whole ad from anywhere, paste it into one box, and a moment later the
job is in Saved with a working "make a CV" button.

## Goals

- One form, one big box: paste the whole ad. An optional link box under it.
- Save puts the job straight into **Saved**, shown as "reading…" until the AI has read it.
- The worker reads the pasted text with AI: the **job title** and **company**, plus the
  usual facts (place, salary, skills, tasks, …), so the detail page looks like any job's.
- "Make a CV" works as for any saved job, from the full pasted text.
- The author can fix the **title** and **company** later on the job's detail page.
- **Web first, then Android** (the author's usual order; the web is the prototype).

## Non-goals

- Share-to-app, reading a link's page from the server.
- A confirm step before saving (the author: "save it and let me fix it later").
- Spotting duplicates (the same ad pasted twice, or an ad the collector also finds).
- Editing the facts by hand; only title and company are editable.
- Matching the "you applied" email to these jobs (it matches profession.hu only); they are
  marked applied by hand.

## Anti-goals (a failure even if it works)

- A hand-added job shows up in **any** feed, its owner's or another account's, or in
  ranking, the run counts or `swipes --mismatches`.
- A hand-added job, its CV, or its pasted text disappears on its own while it is still in
  Saved (the 7-day "live" rule must not apply to it).
- The pasted text ends up in the repo (real ads never go into the repo; tests use invented ads).
- The existing extraction prompt changes (that would mean `PROMPT_VERSION`, a re-read
  and the fact checks for the whole DB).

## How it fits (decided)

- **A posting of its own source**, owned by one account. `postings` is shared by all
  accounts today; a hand-added posting must be tied to its account and filtered out of
  every feed query. The pasted text lives where ad text lives (`posting_details`), so
  `postings_with_ad()` and the tailor step find it unchanged.
- **The like decision is made on save**, so Saved, applied tracking and the CV flow need
  no special case.
- **The AI reading goes through `ai_requests`** (a new kind), done by `job-finder worker`.
  The web never imports the AI modules (the existing rule and its tests).
- **Title and company: a separate small AI call**, not a change to the extraction prompt.
  The facts are read with the existing extraction prompt as it is (same model, same
  `PROMPT_VERSION`), stored in `extractions` like any ad's.
- **If the AI fails or is refused:** the job stays in Saved as "Added job" (the
  title fallback), the text is kept, and the detail page offers **Try again** and the
  title/company edit.
- **Unsave deletes the hand-added job** (posting, text, facts, CVs not sent), since it
  has nowhere else to live. A job marked applied can't be unsaved (as today).
- **Cost:** two small AI calls per added job (the title/company read and the facts).

## Calls made by Claude (to check)

- Only title and company are editable.
- No duplicate check.
- The title fallback is "Added job" / "Hozzáadott állás" (strings file), and it is a
  candidate "your function" for the author: what to show when the AI found no title
  (e.g. the first short line of the paste instead).
- A hand-added job counts as live while it is saved: never closed or expired by the
  collector, its CV kept as long as other saved jobs' CVs.
- The form warns when the paste is under the CV maker's minimum (`MIN_AD_CHARS`, 600
  non-space characters: `cv.error.ad_short`), but saves anyway: the job is still worth
  keeping, and the CV button explains why it can't make one.
- A cap on the paste size (e.g. 30,000 characters) so one paste can't cost much.
- The pasted link is shown as "Open the ad", with no fetching.
- Unsave and Undo: unsaving takes the job out of Saved at once, but the posting is deleted
  only once Undo can no longer bring it back (the hourly cleanup), so Undo still works.
- Saved shows a small "Added" label on hand-added jobs, so they're told apart from found ones.
- Adding works without a master CV too; the CV button then says what's missing, as today.

## Left to the builder (the plan)

- The schema: how a posting gets its owner and source (a new numbered migration, schema
  15), and the new `ai_requests` kind.
- Where the "Add a job" entry sits on Saved (web and app), its wording (Hungarian and
  English strings), and the "reading…" state on the Saved row and detail page.
- How the feed queries, the run counts, dedup and `expire()` skip hand-added postings,
  with tests for each anti-goal above.
- The JSON API for the app: add, edit title/company, retry.
- The Android screens: the add form, the reading state, the edit on the detail page.
- The usual: test-first, the five checks, e2e for the web form, deploy and rollback notes.
