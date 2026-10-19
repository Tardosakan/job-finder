# Job Finder — Design

Date: 2026-10-17 · Author: Lauber Tardos (with Claude) · Supersedes the architecture in `docs/brief.md` (the brief stays as history).

> On approval this document is saved to `docs/superpowers/specs/2026-10-17-job-finder-design.md` and committed. Next step after that is an implementation plan (superpowers:writing-plans). No code is written before then.

## 1. Intent and why

A **general-purpose** job-search tool for Hungary — any kind of job, any experience level, any location in the country — that makes the search **easier and more enjoyable**, and **raises the chance of getting hired**:

- collects new ads every morning from Hungarian job sites (profession.hu first), using each profile's **own saved searches** (keywords, categories, regions),
- filters and ranks them by **preferences the user sets in the app**,
- presents them as a **swipe feed** on the phone,
- for liked jobs, has AI produce a **tailored CV** from a master CV (the main feature),
- tracks each application through to the outcome.

Primarily for the author's own job search; if it works well, possibly a product for friends later. Also a public GitHub portfolio piece.

Nothing about a job field, seniority or city is hard-coded. The author's own target (entry-level IT support / operations / junior security / technician roles around Budapest, from the brief) ships only as an **example profile** with pre-filled searches and preferences.

## 2. Goals, non-goals, anti-goals

**Goals (v1)**
- Reliable daily collection from profession.hu, running unattended on the Asus laptop.
- User-editable preferences with per-preference action (hide / push down / boost) and visible reasons on each job.
- Phone swipe feed served from the Asus.
- Honest AI CV tailoring in Hungarian and English, rendered to PDF.
- Application tracking with stage history and the exact CV version sent.

**Non-goals (v1)**
- Native iOS/Android app (a PWA is enough).
- More sources than profession.hu (designed for, built later).
- Multi-user / friends support (designed for, not built).
- Auto-applying, logging into job sites as the user, or messaging employers.

**Anti-goals (failure even if it "works")**
- The AI adds skills, tools, employers, dates or qualifications not in the master CV.
- A central service that scrapes on behalf of several people (turns the project into the employment intermediary the brief rules out, and multiplies load on sites from one IP). *Updated 2026-10-20 (`docs/roadmap.md`):* it is a portfolio project. Stage A (the author only) is built; a small stage B with trusted testers is possible; a public stage C exists **on paper only** (architecture, DPIA outline, legal route to job data) and would only ever collect through licensed or otherwise allowed sources, never by scraping for others.
- Scraping sites whose robots.txt or terms forbid it (LinkedIn; heavily bot-protected sites such as Indeed), or evading blocks (fake browser user-agents, proxies, captcha solving).
- Silent failure: a broken parser that looks like a quiet morning.

## 3. Constraints

- Runs on the old Asus laptop (Linux Mint) that also hosts Pi-hole; runs as the normal user, not root.
- Python 3.12, `uv`-managed src-layout package already scaffolded (`src/job_finder/`, `job-finder` console script). See `CLAUDE.md`.
- Secrets (API key, any webhook) in `.env`; `*.db` and `logs/` git-ignored (already in `.gitignore`).
- Politeness: once per day, a few seconds between requests, only the user's own searches, honest user-agent `job-finder/<version> (+<github repo url>)`.
- Ads are stored privately for personal use; never republished (matters for the public repo: no real ad data in fixtures beyond minimal anonymised samples).
- Working style: one step per session, every command explained, user runs it and pastes output.

## 4. Decisions made in the conversation

| Topic | Decision |
|---|---|
| Lead goal | Own job search first; product for friends only if v1 works. |
| Build order | Collector (profession.hu) → swipe feed → AI CV tailoring → more sites. |
| Source | Scrape profession.hu search pages as the main source, behind a pluggable source interface; job-alert emails remain a possible later fallback source. |
| Filtering | Preferences set by the user (location/remote, experience/seniority, languages, job types to avoid, category, skills, salary), each with an action and weight. |
| AI reads ads | Yes: AI extracts structured facts from each new ad once; preferences decide deterministically on those facts. |
| After a right swipe | Tailor a CV, then track the application (applied / interview / rejected / offer). |
| CV languages | Hungarian and English. |
| Scope of use | General-purpose: any job, any level, anywhere in Hungary. |
| Other users | One installation = one person. Others would run their own copy once it is packaged (later). No accounts, logins or hosting other people's data in v1. *Updated 2026-10-20:* a hosted multi-user service is no longer an anti-goal but stays unbuilt: stage B (a few testers) maybe, stage C on paper only; see `docs/roadmap.md` §2. Friends' likely platform is phone (iOS/Android). |
| Who codes | Claude writes the files and explains them; the user runs commands/tests and pastes output, occasionally writing a key 5–10 line piece. |
| If ÁSZF forbids automated access | Scraping stops immediately; phase 2 becomes the job-alert email (IMAP) source instead. ÁSZF is read in phase 1, before any scraper code. *Superseded 2026-10-20:* the ÁSZF does forbid it (see Recon facts). Decision: every source becomes an adapter switched in a git-ignored `sources.toml`; profession.hu's is marked "forbidden by ÁSZF VI.1" and off by default, and **the choice is the author's own, in their config**. It stays on until the email-alert adapter (phase 8a) works, then the author reconsiders. Off by default and logged only makes the choice visible, not allowed (`docs/roadmap.md` §4). |
| Morning push | None. The user opens the feed; Discord is used only for the optional health alert. |
| Planning cadence (Claude's call) | First implementation plan covers phases 1–4 only; swipe feed and CV tailoring get their own plans once real data exists. |

### Recon facts (checked 2026-10-17)
- profession.hu `robots.txt` does not disallow `/allasok/...` search pages; HTTP 200 with an honest user-agent; job cards are server-rendered (no JS needed); no captcha seen.
- Per-keyword RSS is disallowed (`Disallow: *?rss$`); the allowed global feed has only the latest 15 of ~18,700 ads → not usable.
- Cards carry: title, company, location (incl. "Hibrid"), experience band ("Nem kell tapasztalat", "1-3 év", "3-5 év"), language ("Német felsőfok"), sometimes salary, tags, posted date; ad id is the numeric suffix in the URL (`…-3007117`).
- ~~Not verified: profession.hu terms of use.~~ **Checked 2026-10-20:** the Felhasználási Feltételek in force from 2026-04-24 ([link](https://www.profession.hu/hu/ff/contract/10113)) forbid automated collection: **VI.1** bans software, scripts and robots for systematic copying and text and data mining, and "kifejezetten tiltja … adatgyűjtését … (data scraping)", unless a separate licence agreement allows it; **VI.7** reserves copyright and the database maker's right (beyond reading, only personal non-commercial saving or printing). The collector (`collect` search pages, `enrich` ad pages) is that kind of access. Consequence and the author's choice: `docs/roadmap.md` §4 and the row above.

## 5. Architecture

```
 systemd timer / cron (morning)
        │
        ▼
 Collector ── Source plugins (profession.hu now; others later)
        │        search pages per keyword → raw cards
        ▼
 Ingest ───── upsert postings by (source, source_id); update last_seen
        │
        ▼
 Card filter ─ cheap hard-hide on card fields (only "certain" preferences)
        │
        ▼
 Detail fetch ─ new postings only; store ad text snapshot
        │
        ▼
 AI extractor ─ cheap model → structured facts (versioned)
        │
        ▼
 Ranker ───── preferences × facts → score + reasons (recomputable)
        │
        ▼
 SQLite (WAL) ◀──────────── Web app (FastAPI) on the Asus
        │                     • swipe feed (PWA on phone)
        ▼                     • preferences screen
 Run health check             • shortlist → CV tailoring → review → PDF
 (+ optional ping)            • application tracker
```

- **Core is a library**, independent of how it is run: collector, ingest, filter, extractor, ranker, CV tailoring are plain modules with no web or scheduler code. The CLI (`job-finder collect`, etc.) and the web app are thin layers over it. This keeps a later packaging/friends version possible.
- **Web app** on the Asus, reachable on the home network; remote access via Tailscale (builder's call on setup). Server-rendered pages with minimal JS for swipe gestures (builder's call: e.g. htmx + a small gesture script); installable as a PWA.
- **Health check:** every run records counts per source/keyword. Zero cards parsed across all keywords, or a parse-error rate above a threshold, raises an alert (Discord webhook or similar, optional) and shows a banner in the app.

## 6. Data model (SQLite, WAL mode, migrations from day one)

Split: **facts about jobs** vs **things that belong to a person**. Personal tables carry a `profile_id` (a single default profile in v1) so a later multi-user version does not need a schema rewrite.

**Job facts**
- `postings` — internal `id` PK; `source`, `source_id` (UNIQUE together); `url`; card fields as shown (title, company, location, experience, language, salary text, tags, posted date); `first_seen`, `last_seen`, `closed_at`; `duplicate_of` (nullable, for cross-site dedup later).
- `posting_details` — posting_id; fetched ad text snapshot; fetched_at.
- `extractions` — posting_id; model + prompt version; structured facts as JSON (required vs nice-to-have languages with level, years of experience, degree required vs plus, work mode, location, category guess, skills/tools mentioned, salary range if any, key tasks); created_at. Re-runnable when prompts improve.
- `categories` + `source_category_map` — the app's own category list covering all fields of work (not just IT), and a per-source mapping.
- `locations` — Hungarian counties and settlements (with coordinates for distance filtering); postings' location text is normalised against it.
- `runs` — per-run and per-source/keyword counts, errors, duration (feeds the health check).

**Personal**
- `profiles` — one row in v1.
- `saved_searches` — profile_id; source; keyword and/or category; region; max pages. The collector runs the union of saved searches (deduplicated), never a whole-site crawl.
- `preferences` — profile_id; group (location, experience, language, job_type, category, skill, salary); match definition (field condition or keyword list with Hungarian word forms, whole-word matching); action (hide / push_down / boost); weight; enabled.
- `decisions` — profile_id, posting_id, swipe (like / pass), decided_at. Never overwritten by filter re-runs.
- Ranking output (score + reasons per posting) is **derived**: computed on read or cached in a table that is rebuilt when preferences or extractions change. Hidden postings are kept, with the hiding reason, in a reviewable "hidden" pile.
- `master_cv` — profile_id; version; structured content (JSON/YAML) with HU and EN wording per item; created_at. Contact details stored separately and never sent to the AI.
- `tailored_cvs` — posting_id, master_cv version, language, content, change list with reasons, model + prompt version, approved_at, rendered PDF path.
- `applications` — profile_id, posting_id, tailored_cv_id actually sent, current stage, next step + date, notes.
- `application_events` — application_id, stage, at, note (full history).

## 7. Preferences and ranking

- Preferences evaluate against **extracted facts first**, card fields as fallback. Keyword preferences use whole-word matching and Hungarian inflection variants (avoid "biztonság" matching *biztonsági őr*).
- Hard-hide is applied at card stage only for preferences the user marks as hide **and** whose card field is unambiguous (e.g. title contains senior/lead/manager/vezető; job type warehouse). Everything else is decided after extraction.
- Score = sum of matched preference weights; no fake 0–100 normalisation. Each card shows its reasons (e.g. "+ Linux, + pályakezdő, − 1-3 év, ⚠ German mentioned").
- Location preferences: county / settlement / distance from a chosen point, plus remote and hybrid.
- No built-in defaults tied to a field; the brief's rules, skill list and keywords become the editable **example profile**.

## 8. AI usage

- **Extractor:** cheap model (Claude Haiku tier) on new postings that survive the card filter (expected ~30–80/day). Strict JSON output validated against a schema; invalid output → retry once → mark extraction failed and fall back to card fields.
- **CV tailoring:** stronger model (Claude Sonnet/Opus tier), triggered only from the shortlist. Rules enforced in prompt **and** in code:
  - only reorder, reword, emphasise or omit items from the master CV; never add facts;
  - post-check flags any skill/tool/employer/date in the output not present in the master CV, and blocks approval until resolved;
  - use the ad's wording only where the master CV supports it;
  - return a change list with a reason per change;
  - output language follows the ad's language, user can override.
- Personal contact data is never sent; inserted at PDF render time locally from one template (builder's call on renderer, e.g. HTML template → WeasyPrint).
- One-time **CV import**: AI-assisted conversion of the user's existing HU and EN CVs into the structured master CV, reviewed by the user.
- API key in `.env`; per-call token usage logged in the DB so cost is visible.

## 9. Build phases (each tested before the next)

> Phases 1–7 are done. From phase 8 on, `docs/roadmap.md` §8 replaces the list below (sources behind adapters → profiles and CV import → one-tap tailored CV + cover letter → tracker → README).

1. Reachability + ToS read (user reads ÁSZF); save 1–2 sample pages as test fixtures (anonymised). **Branch:** if ÁSZF forbids automated access, phase 2 builds the email-alert source instead.
2. Source interface + profession.hu collector/parser (or email-alert source, per phase 1); parser tests on fixtures.
3. SQLite schema + migrations; ingest with dedup by (source, source_id); second run adds nothing.
4. Run log + health check; scheduled morning run that survives a reboot.
5. Detail fetch + AI extractor.
6. Preferences + ranker (seeded from the brief), CLI output of ranked jobs with reasons.
7. Web app: swipe feed, hidden pile, preferences screen; PWA on the phone.
8. Master CV import + CV tailoring + review + PDF.
9. Application tracker.
10. README / portfolio polish (architecture, limitations, no real ad data).
11. Later: second source (cvonline.hu or jobline.hu, after checking their robots/terms) + cross-site dedup.

## 10. Left to the builder

Library choices (HTTP client, HTML parser, migration tool, web framework details, PDF renderer), test layout, exact prompt wording, schedule time, retry/backoff values, UI styling, Tailscale vs LAN-only.

## 11. Risks

- profession.hu changes markup or blocks the user-agent → health check catches it; email-alert source is the fallback.
- ToS may forbid automated access → the user reads ÁSZF in phase 1; if forbidden, scraping stops at once and the email-alert source replaces it. *2026-10-20:* it does forbid it (VI.1); the author keeps the adapter on by their own choice until the email-alert adapter works (`docs/roadmap.md` §4).
- AI fabrication in CVs → code-level post-check + mandatory human review.
- Old laptop reliability (sleep, disk) → systemd timer with `Persistent=true`, DB backups.
- Scope creep: three sub-projects in one; the build order above is the guard.
- **Same-site reposts (seen in the first live run, 2026-10-17):** an employer reposts the same ad under a new id, e.g. OZEKI "Informatikus Termékkonzulens - Debrecen" as 3029907 and 3028775, MÁV "IT biztonsági szakértő" as 3029244 and 3029265 (posted two minutes apart). `(source, source_id)` dedup keeps both. A later phase marks near-duplicates (same company + title + location, posted close together) with `postings.duplicate_of`, the same column cross-site dedup will use, so the swipe feed shows each job once.
- **Work mode is mixed into the location text** ("Hibrid • Budapest XIII.kerület"). The AI extractor (phase 5) should split work mode from place; the card's `data-location-id` (e.g. `Pest_megye,_Budapest`) gives county and settlement in a clean form.

## 12. Verification

- Parser unit tests on saved fixture pages; ingest idempotency test (two runs, same row count).
- Ranker tests: given facts + preferences → expected score and reasons, including the "előny vs elvárás" and "biztonsági őr" cases.
- Extractor: schema validation tests with recorded model responses (no live API in tests).
- CV tailoring: post-check test that an injected fake skill is flagged.
- End to end: a scheduled run on the Asus fills the DB, the phone opens the feed, a like → tailored PDF → application recorded.
- `uv run pytest`, `uv run ruff check .`, `uv run pyright` clean.
