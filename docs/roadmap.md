# Job Finder — Roadmap (stages A, B, C)

Date: 2026-10-20 · Author: Lauber Tardos (with Claude) · Builds on `docs/design.md` (phases 1–7 done).
This is a planning document, not an implementation plan: each phase below gets its own
`docs/plan-phase-N.md` before any code.

## 0. The principle that decides every design question

**Everything should be easier and less effort for the user.** When two designs compete, the
one that asks less of the user wins, unless a mistake would reach an employer.

What that means in practice:

- **Human checks only where a mistake reaches an employer:** the master CV's facts (checked
  once) and what actually gets sent (each tailored CV and cover letter). Nowhere else.
- **The master CV is reviewed once.** The review screen highlights only the low-confidence
  fields: the ones the AI flags itself, plus the ones code checks catch (dates that don't
  add up, a skill that's in no job, an empty field that most CVs have). Everything else is
  shown but not asked about.
- **A draft profile is active immediately** with sensible defaults. The user tunes it by
  swiping, not by filling in a form first.
- **The second language** (HU ↔ EN) of the master CV is generated once, skimmed once and reused.
- **Tailored CV and cover letter** show their changes highlighted against the master CV.
  Approval is one tap.
- **The master CV is updated in plain words** ("add my honeypot project"). The AI proposes the
  structured change, and the user approves it like any other change.
- **One master CV, shared by all profiles.**

## 1. The headline goal

**Cut the time per application from an hour or more to a few minutes.**

```
collect → rank → swipe → (saved job) one tap: tailored CV + cover letter
        → review the highlighted changes, edit if needed → approve
        → the user applies on the site themselves → mark applied
        → (later) follow-up reminder
```

- **The app never sends an application.** No auto-apply, no logging into job sites, no
  messaging employers. The user does the last step.
- **Cover letter rules**, enforced in the prompt and checked in code where possible:
  - short (a few paragraphs);
  - why this role;
  - 2–3 concrete matches between the master CV and the ad;
  - a clear close;
  - no stock phrases ("I am writing to express my interest…");
  - nothing that isn't in the master CV;
  - in the ad's language.
- The tailored-CV rules from `design.md` §8 stay: reorder, reword, emphasise or omit only.
  A code post-check flags any skill, tool, employer, date or qualification not in the
  master CV, and blocks approval until it's resolved.

## 2. Stages: portfolio first

| Stage | Who | What gets built |
|---|---|---|
| **A** | The author only, on the Asus | Built fully: several profiles, more sources behind adapters, CV → master CV → draft profile, tailored CV + cover letter, tracker. |
| **B** (maybe) | A few trusted testers | Small: the same app, with each tester as a user. Only if A works well and only after the GDPR items in §7 for B are done. |
| **C** | The public | **On paper only:** this architecture, a DPIA outline and the legal route to job data for commercial use. No build. |

It is a portfolio project. A product is a possible later option, not the plan. Stage A code is
still shaped so C would need no rewrite: `users → profiles`, collect once / rank per user,
source adapters.

**First imagined B/C user:** a final-year student or recent graduate in Hungary looking for an
entry-level job, IT first.

## 3. Stage A in detail

### 3.1 Profiles

- The author runs at least two profiles, each with its own saved searches and weights. Code
  must not assume two.
  - **Technical:** helpdesk, IT support, junior SOC.
  - **GRC / compliance:** junior IT audit, risk advisory, privacy/DPO assistant, junior GRC,
    compliance analyst.
  - Maybe later, a third: field service / hardware repair.
- **Purpose:** compare which route brings better jobs, and which jobs the author actually
  swipes right on.
- Collected ads are shared: collected once, ranked per profile.

### 3.2 Morning view

- **Separate feeds, with a profile switcher at the top.** No mixed feed.
- A profile's feed holds the postings its own searches or alerts found, ranked by its own
  preferences. *(My call: today the feed shows every active posting, because there is only one
  profile. With several profiles, "found by this profile" becomes the filter. See §6.)*

### 3.3 An ad that belongs to several profiles

- It shows in whichever feed is opened first.
- **One swipe records a decision in every profile whose feed contains it.** Each decision
  gets that profile's own ranking snapshot and preferences fingerprint.
- **Undo removes all of them.** The ad does not come back in the other feed.
- The card shows an **"also in ‹profile›"** tag.
- The comparison report counts these as **"shared"**, not as evidence for either route.
- *(My call:)* if the other profile hides the ad, it gets no decision there and stays in that
  profile's Hidden tab.

### 3.4 Comparison report

A CLI command in the style of `swipes --mismatches`, over a chosen period (e.g.
`job-finder compare --since 2026-11-01`). Per profile, with "shared" ads counted separately:

- new jobs;
- liked, and the like rate (likes ÷ swiped);
- applied;
- typical score (median);
- how many posted a salary, and its range;
- the preferences that fired most often.

A web view can come later; CLI first.

### 3.5 AI calls stay out of the web app: requests and a worker

- The web app stays offline (`IPAddressDeny=any`, imports no AI module, enforced by a test).
  "Generate CV + cover letter" on the phone **writes a request row** (an ordinary JSON POST,
  same CSRF rules as swipes).
- A **separate worker unit** (`job-finder-worker.service`) picks up requests, calls Claude,
  stores the result and marks the request done. Its only outbound network is the Anthropic API.
  The phone sees "generating…" and then the result.
- The same worker later runs the other on-demand AI jobs: CV import, plain-words CV updates,
  the second-language version.
- **Cost cap** *(my call; this was not discussed)*: a monthly limit in the config. The worker
  refuses new requests above it and says so on the phone. Usage already lands in `ai_calls`.

## 4. Sources: one interface, switched in config

### 4.1 Design (decided)

- **Every job source is an adapter behind one interface.** It turns its own input into the
  existing `JobCard` / `AdDetail` records. Ingest, cross-source dedup, AI facts, ranking,
  swipes and the web app stay source-agnostic.
- **On/off in a git-ignored `sources.toml`**, one `[sources.<name>]` table per adapter, holding
  that adapter's own settings:
  - profession.hu: its saved searches;
  - IMAP: mailbox, folder and sender filter;
  - aggregators: query terms;
  - ATS: company board names.

  An example file ships in the repo.
- **Each adapter declares its terms status in code**, so anyone who copies the repo sees it
  before flipping the switch. Examples: `"official API"`, `"own inbox"`,
  `"forbidden by ÁSZF VI.1"`.
- **A source marked forbidden is off by default.** When the config turns it on, the run log
  records that it ran and under which terms status.
- **Visible, not allowed.** The off-by-default switch and the log entry only make the choice
  visible. They do not make it allowed. With the profession.hu adapter on, the app still does
  what profession.hu's terms (VI.1) forbid.
- **The existing profession.hu collector becomes one adapter, unchanged in behaviour.**
- **Easy to leave out.** The profession.hu adapter lives in its own module that nothing else
  imports. Adapters are found through a registry keyed by name, so deleting that module (for a
  public repo, say) leaves a working app.
- **The author's choice (2026-10-20):** the profession.hu adapter stays available, and the
  author decides in their own `sources.toml` whether it is on. For now it stays on, until the
  email-alert adapter (phase 8a) works. Then the author will reconsider.

### 4.2 Planned adapters, in order

1. **Email alerts (IMAP).** The job-alert emails that sites send to the author's own inbox.
   This is the service used as intended. For profession.hu alerts, the adapter stores the
   posting under source `profession.hu` with the id from the ad link, so it merges with
   scraped postings without any extra dedup.
2. **ATS public job APIs**: Greenhouse, Lever, Workable. These are published so that
   companies can show their jobs elsewhere. They need a list of companies (boards) to follow,
   which the author keeps in the config. Few Hungarian entry-level employers use them, so
   the yield is likely small, but the data route is clean.
3. **Aggregator APIs**: Jooble, Careerjet, **only if their terms allow** this use (not checked yet).
4. **Share-to-app**: the PWA as an Android share target. The user shares the ad's **text**
   (not only the link) from any site or app, so the app never fetches the site itself.

**Open point for the 8a plan:** ad pages. Today `enrich` fetches every new ad page from
profession.hu, which is also automated access. With the profession.hu adapter off,
email-alert postings have only what the email carries. The 8a plan decides whether that is
enough for useful AI facts, or whether those postings rank on card facts only.
*The author's decision (2026-10-20):* ad pages are fetched only while the profession adapter
is enabled in `sources.toml`. With it off, email-alert postings get AI facts from the email
text only.

### 4.3 Site recon (checked 2026-10-19/20)

robots.txt was fetched with the project's honest user-agent. Only terms pages were read; no
job pages were fetched for this. Overlap with profession.hu was **not measured**. It is a
judgement from public information, and the email alerts will let us measure it later.
I'm not a lawyer; this table records what the documents say, not legal advice.

| Site | Operator | robots.txt | Terms on automated access | API / feed | IT entry-level relevance | Overlap with profession.hu | Verdict |
|---|---|---|---|---|---|---|---|
| **profession.hu** | profession.hu Kft. | Allows `/allasok/` search pages; per-keyword RSS disallowed | **Forbidden.** Felhasználási Feltételek in force from 2026-04-24, **VI.1**: no software, scripts or robots for "adatok szisztematikus kimásolása, szöveg- és adatbányászat"; "kifejezetten tiltja … adatgyűjtését … (data scraping)". Only exception: a separate licence agreement. **VI.7**: copyright and database maker's right reserved; beyond reading, only personal non-commercial saving or printing is allowed. Also forbids using the content for software development or AI training. | No public API. The global RSS has only the latest 15 ads. Job-alert emails exist. | High: the largest Hungarian board | — | Adapter stays, marked "forbidden by ÁSZF VI.1", off by default; the author's own config decides (§4.1). Email alerts are the clean route. For stage C: a licence or nothing. |
| **dreamjob.hu** (checked 2026-12-15) | MasterMedia Hungary Zrt. | Allows `/allasok/` | **Forbidden:** ÁSZF, no "automatizált scraping, robot vagy bot" | None found | All fields, 10,953 ads | Unknown | Adapter built 2026-12-15, off by default; the author's own config decides. Next: No Fluff Jobs (`docs/superpowers/specs/2026-12-15-more-sites-design.md`). |
| **Dev Radar** (devradar.hu, checked 2026-12-15) | Digital Dynamics | Filtered job lists disallowed (not read) | **Allowed for personal use:** §7 asks permission for commercial bulk extraction only; ask before any public version | Official MCP interface, no key | IT only, 750 ads in Hungary | Unknown | Adapter built 2026-12-15, off by default. Ad texts may be cut at 4,000 characters. |
| **Himalayas** (himalayas.app, checked 2026-12-15) | Himalayas | Not read: only the API is used | **Allowed** (terms §113): link to its `applicationLink`, name it as the source, don't pass jobs on to other sites | Official JSON API, no key | Remote only; "it support" 50 jobs open to Hungary | Low | Adapter built 2026-12-15, off by default. Searched by job name: its entry-level list is mostly odd jobs. |
| **Jobicy** (jobicy.com, checked 2026-12-15) | Jobicy | Not read: only the API is used | **Allowed** ("Fair use"): credit and link to Jobicy | Official JSON API, no key; last 7 days | Remote only, 139 jobs, two thirds senior or director | Low | Adapter built 2026-12-15, off by default. |
| **cvonline.hu** | CVO Digital Kft. | `Crawl-delay: 10`, `Disallow: /search/` | Job-seeker terms (2018) §5.10: the ad and CV collection is a protected database, and any unauthorised use of all or part of it is unlawful. §5.11: no commercial use of the job-seeker services. Employer ÁSZF (2025-07-01) 2.2.3: no automated extraction of the CV database. | None found | Medium–high: called the #2 general board (2020) | Likely high: employers often post on both | Adapter built 2026-12-15, off by default; the author's own config decides. `/search/` is disallowed, the list it reads (`/hu/allashirdetesek?search=`) is not; 10 s between requests. Also lists jobs in Austria: dropped by place. |
| **jobline.hu** | HVG Kiadó Zrt. (the HVG Állásbörze terms cover hvgallasborze.hu, jobline.hu, frissdiplomas.hu) | Only a Cloudflare content-signals comment, no rules | **Current terms not read** (`/adatvedelem` returned 404; only an old third-party copy found) | None found | Medium; **frissdiplomas.hu** targets graduates, the first imagined user | Unknown | Read the current terms before anything else. Email alerts if offered. |
| **No Fluff Jobs (HU)** | No Fluff Jobs (Poland) | `Disallow: /hu/posting/` and `/api/`; the ad pages (`/hu/job/…`) are allowed | **Forbidden** (read 2026-12-15, §2.8–2.9): no systematic downloading | No official public API | High for IT (IT-only), but few entry-level roles | Partial: IT ads only | Wanted by the author, not built: ~350 jobs in Hungary, how to read past the first 100 is unsolved. |
| **NFSZ VMP** (vmp.munka.hu) | Nemzeti Foglalkoztatási Szolgálat (public employment service) | vmp.munka.hu: fetch failed. nfsz.munka.hu: allows `/`, blocks `/nfsz/` | **Terms not found** | No open data or API found; only aggregate statistics | Low for IT; more relevant for a field-service profile | Low (a different employer mix, more public sector and manual work) | Ask NFSZ for data under public-sector information reuse (EU Open Data Directive 2019/1024). No scraping. |
| **karrierportal.hu** | ATS vendor | 404 (none) | Only a cookie policy found | — | — | — | **Excluded:** it sells recruitment software that hosts client career sites (`*.karrierportal.hu/allasok`). It is not a job board. |
| **workania.hu** | (Alma Media) | — | — | — | — | — | **Excluded:** closed in 2020, now redirects to almacareer.com. |
| **LinkedIn** | LinkedIn | `User-agent: * Disallow: /`; automated access needs written permission | Forbids scraping | Partner APIs only | High | High | **Excluded** (anti-goal in `design.md`). |
| **Indeed** | Indeed | Allows search for `*` | Terms forbid scraping and automated access | No open job-search API | Medium | High (aggregates other boards) | **Excluded** (anti-goal in `design.md`). |
| Jooble, Careerjet | — | not checked | **not checked** | Publisher/partner APIs exist | Medium (aggregators) | High (they aggregate) | Check terms in phase 8c. |
| **Greenhouse** (checked 2026-10-21) | Greenhouse | API host: only `/embed/` disallowed | Documented Job Board API; "Job Board data is publicly available"; no GET limits stated | Yes: `boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true` | Low–medium (smaller and international employers) | Low | **Built in 8b**, terms status "official public API". |
| **Lever** (checked 2026-10-21) | Lever | `Allow: /`, `Crawl-delay: 1` | Documented Postings API; "published postings are public and may be scraped by third parties" | Yes: `api.lever.co/v0/postings/{board}` (EU: `api.eu.lever.co`) | Low–medium | Low | **Built in 8b**, "official public API". |
| **Workable** (checked 2026-10-21) | Workable | nothing disallowed; `Content-Signal: ai-input=yes, ai-train=no` | The help center offers the public jobs list; less formal than the two above. We read ads into an AI (allowed), never train | Yes: `apply.workable.com/api/v1/widget/accounts/{board}` | Low–medium | Low | **Built in 8b**, "public endpoint (Workable help center)". |
| **Teamtailor** (checked 2026-10-21) | Teamtailor | — | Official RSS feed "for sharing job data with other systems"; "all feed data is publicly available" | Yes: `{board}.teamtailor.com/jobs.rss` | Low | Low | **Built in 8b**, "official public RSS feed". |
| Personio | Personio | — | Official XML feed for job boards, turned on by the company | Yes: `{board}.jobs.personio.de/xml` | — | — | Later: no Budapest board found to test against. |
| SmartRecruiters | SmartRecruiters | `User-agent: * Disallow: /` (only LinkedInBot allowed) | Documented, but robots.txt says partners only | Partner API | — | — | **Not built.** |
| Recruitee | Recruitee | — | Token required from 2027-02-10, made inside the company | Company-only | — | — | **Not built.** |
| Workday, SuccessFactors, Taleo, Avature | — | — | No documented public jobs API for third parties; Workday's `/wday/cxs/` JSON is internal | No | High (the big shared-service centres) | High | **Not covered:** their ads reach the app through job-site alert emails (8a.2) and later share-to-app (8d). |

Sources:
- [profession.hu Felhasználási Feltételek, 2026-04-24](https://www.profession.hu/hu/ff/contract/10113), [profession.hu Rólunk](https://www.profession.hu/rolunk/)
- [cvonline.hu felhasználási feltételek](https://www.cvonline.hu/hu/allasportal/felhasznalasi-feltetelek), [cvonline.hu ÁSZF](https://www.cvonline.hu/hu/content/aszf)
- [HVG Állásbörze terms (third-party copy)](https://adoc.pub/hvg-allasbrze-felhasznalasi-feltetelek.html)
- [vmp.munka.hu](https://vmp.munka.hu/), [KRTK Adatbank](https://adatbank.krtk.mta.hu/en/?p=2634)
- [Economx on Workania's closure](https://www.economx.hu/vallalatok/2020/10/13/allasportal-allaskereso-workaniahu-munka-fizetes-715496/)
- [Indeed legal](https://hu.indeed.com/legal)

## 5. Architecture for stage C (on paper)

```
             ┌─────────────── shared, collected once ────────────────┐
 adapters ──▶│ ingest → postings (source, source_id) → cross-source    │
 (licensed,  │ dedup (duplicate_of) → ad text → AI facts per ad (once) │
  APIs, own  └──────────────────────────┬──────────────────────────────┘
  inboxes)                              │ facts, never re-asked per user
                                        ▼
 users ─▶ profiles ─▶ saved searches / alerts ─▶ "found by" links
                    ─▶ preferences ─▶ ranking per profile (computed on read)
                    ─▶ decisions, master CV, tailored CVs, cover letters, applications
                                        │
 web app (no AI, no outbound network) ──┤── request rows ──▶ worker (Claude)
```

- **Collect once.** Postings, ad text and AI facts belong to no one. One AI call per ad
  serves every user, so the AI cost grows with the number of ads, not users.
- **Rank per user.** Ranking is deterministic code over facts and a profile's preferences,
  computed on read, as it is today.
- **`users → profiles`.** A user owns one master CV and several profiles. Personal tables keep
  their `profile_id`. CV tables take a `user_id`.
- **Source adapters + cross-site dedup.** Each adapter declares its terms status. In stage C
  only adapters with a lawful route run: licences, official APIs, users' own forwarded alerts,
  and share-to-app. Dedup marks the same job from two sites with `postings.duplicate_of`,
  matching on normalised company + title + place within a posting-date window. Feeds and
  decisions use the canonical posting.
- **Collection scales with ads, not users.** The collector runs the union of all users'
  searches. In C, broad category searches would replace per-user keywords, and per-user
  queries only filter.
- **Web and worker are split.** The request/worker split of §3.5 is the same in A and C.
- **Auth.** Stage A and B: the Tailscale login header, mapped to a `users` row. Stage C would
  need real accounts. That is the one layer C replaces, and it is kept in the middleware only.

## 6. What the current code needs to change

The schema already does most of the work: `profiles`, with `profile_id` on `saved_searches`,
`preferences` and `decisions`; `postings` keyed by `(source, source_id)`; `postings.duplicate_of`;
and the `Source` / `DetailSource` protocols in `sources/base.py`. What's left:

| Area | Today | Change |
|---|---|---|
| Source wiring | `cli._default_sources()` imports `ProfessionSource` directly | A registry of adapters keyed by name. `sources.toml` loader. Each adapter declares its terms status. `cli` and `pipeline` know only the registry. |
| Adapter interface | `Source.search(keyword, max_pages)` and `DetailSource.fetch_ad(url)`, both page-shaped | A wider `collect(settings) → list[SearchOutcome]` that suits an inbox or an API too. The profession.hu adapter wraps today's search loop unchanged. Ad-page fetching becomes optional per adapter. |
| Run log | `runs` + `run_searches(source, keyword)` | A new migration records, per run, which adapters ran with which terms status (and flags a forbidden one that was enabled). The health check works per adapter. |
| Saved searches | Per profile, profession.hu keywords; the collector runs their union | Keep. Add a "found by" link (`posting_id`, `saved_search_id`, or alert id) so a feed can show only its own profile's finds. Email alerts map to a profile in the config. |
| Feed | `ranked_jobs()` takes every active posting | Filter by "found by this profile". Leave out postings that are `duplicate_of` another. |
| Profiles | `default_profile_id()` everywhere | The profile comes from the request (the switcher) and is checked to belong to the user. The CLI gets `--profile`. |
| Decisions | One per `(profile_id, posting_id)`, single undo | A swipe writes one row per profile whose feed contains the ad, grouped by a shared `swipe_group` id, so undo removes the group. |
| Users | None | A `users` table and `profiles.user_id`. The allowed Tailscale login(s) map to a user. One user in stage A. |
| CV | None | `master_cv` (per user, versioned, HU + EN, confidence flags), `tailored_cvs`, `cover_letters`, `generation_requests`. Contact details stay out of AI calls (`design.md` §8). |
| Worker | None | `job-finder worker` + a hardened systemd unit (outbound only to the Anthropic API) + a cost cap. |
| Card link | "Open on profession.hu ↗" | The source's display name comes from the adapter. |
| Repo going public | profession.hu-specific code in `sources/` | The profession.hu adapter is one module that can be deleted. Fixtures stay anonymised. |

## 7. Legal and GDPR items to check

Not legal advice: these are the questions to answer, and for B and C, to get answered properly.

### 7.1 Job data

- **Terms (ÁSZF / Felhasználási Feltételek).** profession.hu VI.1 forbids automated
  collection (§4.3). It binds the user of the site. For stage A this is the author's own
  risk and choice (§4.1). For B and C, use only sources whose terms or licence allow it.
- **robots.txt.** It is a technical signal, not a permission. A site can allow a path in
  robots.txt and still forbid scraping in its terms (profession.hu does).
- **EU database right** (sui generis, Directive 96/9/EC, Art. 7). It protects a database
  whose maker invested substantially. It forbids extracting or re-using a substantial part,
  and also the repeated, systematic extraction of insubstantial parts (Art. 7(5)), which is
  what a daily collector does. The CJEU's *CV-Online Latvia v Melons* (C-762/19, 2021), a
  case about a job-ad search engine, says it infringes when it risks the maker's investment.
  profession.hu (VI.7) and cvonline.hu (§5.10) both claim this right.
- **Text and data mining exception** (DSM Directive 2019/790, Art. 4, implemented in
  Hungarian copyright law). Mining lawfully accessible content is allowed unless the
  rightholder has reserved it "in an appropriate manner, such as machine-readable means" for
  online content. profession.hu reserves it in its terms text, not in robots.txt. **To check:**
  whether a reservation in the terms counts, and whether AI fact extraction is "mining" at all.
- **Copyright in the ad text.** Storing ad text privately for personal use is one thing.
  Showing it to other users (B, C) is re-use. In C, show facts and a link, not the ad text,
  unless licensed.
- **Stage C route to job data:** a licence or data agreement with the boards (profession.hu
  names this route itself in VI.1); official and aggregator APIs under their terms; public
  sector data (NFSZ, via the Open Data Directive); users' own alerts and shares.

### 7.2 Personal data (GDPR)

- **Stage A:** the author's own CV, for their own job search. That is most likely the
  household exemption (GDPR Art. 2(2)(c)). Job ads may contain recruiters' names and
  emails: keep them only as part of the ad, and don't build anything on them.
- **Stage B:** the household exemption ends. The author becomes the **controller** of the
  testers' CVs. Needed:
  - a short privacy notice;
  - a legal basis (consent or contract);
  - Anthropic as **processor** under its commercial terms and DPA, with the transfer outside
    the EU covered (DPF or SCCs);
  - retention limits;
  - export and delete on request;
  - no special-category data (health, photo, religion, and so on) in the master CV, with a
    warning in the import.
- **Employment intermediation (C):** check whether matching jobs for job-seekers at scale
  counts as munkaközvetítés under Hungarian law (the Flt. and the private employment agency
  rules), which would need registration. The brief ruled out becoming one.
- **EU AI Act (C):** Annex III lists, as high-risk, AI used *by or for employers* to recruit,
  target job ads or filter candidates. A job-seeker-side ranker and CV helper does not look
  like that, but check.

### 7.3 DPIA outline for stage C

A DPIA is likely required (profiling and new technology at scale; check NAIH's Art. 35(4) list).

1. **Description:**
   - Data: CV, profiles, swipes, generated documents, ad data.
   - Purposes: ranking, tailoring.
   - Recipients: Anthropic as processor; hosting.
   - Retention.
2. **Necessity and proportionality:**
   - Contact details never go to the AI.
   - Only the CV parts needed for a task are sent.
   - Ranking is deterministic code, explainable through its reasons.
3. **Risks to users:**
   - A CV leak.
   - Invented facts reaching an employer.
   - Special-category data in CVs.
   - Opaque ranking that hides good jobs.
   - The transfer to the US.
   - Lock-in.
4. **Measures:**
   - The code post-check against invented facts.
   - Mandatory review before anything is used.
   - The Hidden tab with its reasons.
   - Encryption at rest.
   - Export and delete.
   - The processor DPA.
   - Minimal logs.
   - A cost and abuse cap.
5. **Consultation and sign-off:** the DPO or an advisor, and NAIH if the residual risk stays high.

## 8. Phases for stage A

### Priority order (the author's, 2026-10-22)

This order decides what comes next. It overrides the phase numbers below, which stay as
names.

1. **README / portfolio write-up** (was 12): for a recruiter or hiring manager.
   *Pushed back (the author, 2026-11-12): until the more important items are done. The
   README is mostly written; to catch up: "Limitations and what's next" (profiles and the
   master/tailored CV are done; check the ranking plans), the newer features (accounts,
   CV, distance, applied email, Filters), maybe a second screenshot.
   Checked 2026-11-13: the alert fixtures and `docs/plan-phase-8a-2.md` already use
   made-up names (Teszt Elek, Példa Kft., `@example.com`); the newer features are in
   "What it does"; "Limitations and what's next" brought up to date.
   The second screenshot (Saved + Filters, `docs/img/phone-saved-filters.png`) is in
   "What it does" since 2026-11-15.*
2. **Ranking tuning** (§ "Ranking tuning"): the field/role rule and the ad-age penalty.
   *Done 2026-10-22: `docs/plan-ranking-families.md`, `docs/plan-ad-age.md`.*
3. ~~**Share-to-app** (8d).~~ *Dropped 2026-11-13 (a link can't be read reliably); replaced
   by **Add a job by hand**: paste a whole ad into Saved to make a CV for it,
   `docs/superpowers/specs/2026-11-13-add-job-by-hand-design.md`. Server + web done and
   deployed 2026-11-13 (`docs/plan-add-job.md`, schema 15); Android done the same day
   (step 18, `docs/plan-android-step-18.md`, app `91e62d0`, checked on the phone).*
4. **Design pass:** a design system, mockups of every existing and planned screen, then a
   restyle. Built later with the frontend-design plugin and Ponytail lite. Includes a
   **filter settings screen**: the profile's wanted job types (role families), and later
   its other filters, edited in the app instead of in TOML; the CV step (9d) pre-fills it.
   *The filter screen is done: Filters as a form (Where, Job types, My level, Languages,
   Hide titles), filled in from the approved CV, `docs/plan-filters-form.md`; deployed
   2026-11-12. The design system and mockups were done 2026-10-22 (`docs/design/`), the
   web restyle R0–R6 on 2026-10-23 (`docs/plan-restyle.md`), and the Android app uses the
   same tokens (`ui/theme/`): the design pass is done (checked 2026-11-13).*
5. **Native Android app** (the author's choice, 2026-10-23): **Kotlin + Jetpack Compose**,
   built together so the author learns it (their pieces marked "your function", as here).
   It replaces the PWA as the phone app; phase 7's "PWA, not native" was right for the
   first version, and the web app stays the **prototype**: designs are settled there
   (cheap to change and deploy), then copied. Order:
   1. **Finish the restyle:** R6 (Saved as a list). *Done 2026-10-23.* From here, no web-only polish beyond
      what a phone check needs; it would be redone in the app.
   2. **A JSON API** on the Asus beside the HTML pages: feed (with List's sorts), detail,
      decisions and undo, saved and applied, filters, run status. Same Tailscale login
      check; JSON POSTs as now.
   3. **The app, screen by screen:** project setup (Android Studio, an emulator, the
      phone over Tailscale), the Feed list, the detail, swiping, Saved, Filters, Me.
      Share-to-app (8d) becomes the app's own share target.
   Its own plan before step 2.
6. **Profiles** (9a): done as accounts (one person each, picked by the Tailscale login),
   `docs/plan-phase-9a-accounts.md`; design `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`.
7. **Master CV** (9b, 9c).
8. **Tailored CV** (10): done as 9c, `docs/plan-phase-9c-tailored-cv.md` (2026-10-28).
   The **cover letter** moved to later (the author, 2026-10-27: most employers don't ask
   for one). **The photo upload** is done (9d: set on Me, schema 11, the CV gets it).
   **Layout B and the researched wording** (2026-11-10, `docs/plan-cv-layout.md`): the
   classic Hungarian layout, birth date + licence, the profile-style summary, verb
   bullets. **Rules, portfolio and links** (2026-11-11, `docs/plan-cv-portfolio.md`):
   summary rules without samples, a "Portfólió és linkek" section, Opus writes the CVs,
   a root said twice is caught. Open: results in the master CV. (The Android portfolio editor works,
   checked 2026-11-14.)
9. **The author's phone list (2026-10-29)**, after step 13 (`docs/plan-android-step-13.md`):
   in-app **Filters** (pick job types: a server endpoint that saves them; built as step 14,
   `docs/plan-android-step-14.md`, 2026-10-29); the **CV**: one
   language at a time with a switch, an edit that changes both (the server translates it),
   an edit button you can see (*done as step 15, `docs/plan-android-step-15.md`, deployed
   2026-10-31, checked on the phone 2026-11-12; open: the mirror translates too word for
   word*); **sort by distance** (a home place, each job's place as a
   distance; *built 2026-11-12, `docs/plan-distance-sort.md`: home is the approved CV's
   town, straight-line km, remote shows none*).
10. **Application tracking** (11). Started: the "you applied" email marks a liked job
   applied (9e, `docs/plan-phase-9e-applied-email.md`, 2026-10-29).
   **Notifications and their settings:** the phone hears when an email marked a
   job applied (and the other events worth a notification), with settings for which ones.
   *First one done 2026-11-12: the morning notification ("New jobs are in" after 8:00,
   once a day, a Me switch), `docs/plan-android-step-16.md`. Second done 2026-11-13:
   "Marked applied" when a confirmation email marked a liked job (its own Me switch),
   `docs/plan-android-step-17.md`; its end-to-end test waits for a real confirmation.*
   *On hold (the author, 2026-11-13): no more notifications until the author asks. The
   switches moved from Me to their own Notifications screen (a bell item on Me).*
11. Then: more sources (8c, 8a step 3), the non-tech generalisation (§ "Not
   tech-specific"), stage B/C. *More sources: asked for on 2026-12-15;
   dreamjob.hu, cvonline.hu and Dev Radar run, Himalayas and Jobicy too (on since 2026-12-16).*
12. **Motion pass (Android)** (the author, 2026-11-14; to come back to): a smoother feel.
   *Part A done 2026-11-16 (app `1af40a1`, `docs/plan-android-step-20.md`): haptics,
   `animateItem()`, the card behind growing. Part B done 2026-11-16 (app `4e8720e`,
   `docs/plan-android-step-21.md`): Saved and Me grow out of their icon, Back and the back
   gesture shrink them into it. Left: the job's title flying into the detail, shimmer,
   a baseline profile (would also smooth the first open after start-up).*
   Ideas, best value first: shared element transitions (a job's title flies from
   Feed/Saved into the detail; `SharedTransitionLayout` around `NavDisplay`), predictive
   back, haptics at the swipe threshold and the fly-out, `Modifier.animateItem()` on the
   Saved and Feed lists (stable keys), the card under the top one growing as you drag,
   shimmer skeletons while loading (`compose-shimmer` or our own), a baseline profile.
   Later maybe: Lottie for empty/done moments. Today: `CardStack.kt` (spring/tween),
   `navigation/Transitions.kt` (200 ms slides), `AnimatedVisibility` in `CvSections.kt`.
13. **Engineering notes** (the author, 2026-11-14; to come back to): show the
   engineering in the portfolio. *(1)–(4) built 2026-11-18 on `feat/engineering-notes`:
   CI's `audit` job + `.github/dependabot.yml` (it found 7 advisories: certifi,
   opentelemetry-api, pypdf, soupsieve upgraded), `nosniff` + `Referrer-Policy:
   same-origin`, `JOB_FINDER_LOG_FORMAT=json`, `job-finder restore-drill` + a monthly
   timer + `docs/restore.md`. (5)–(9) and the README section done 2026-11-18 on
   `feat/eng-notes-2`: (5) was already there (`job-finder usage --days`, the morning cost
   message); (6) `docs/api/openapi.json` (a test keeps it current), version 1.0.0,
   `CHANGELOG.md`; (7) TalkBack headings and the CV sections' open/closed state (app
   `feat/talkback`; the card's Like/Pass actions were there); (8)
   `docs/security-review.md` (found and fixed: Docker's userspace Tailscale, a look-alike
   alert host); (9) `Dockerfile` + `compose.yaml` (`docs/docker.md`, built in CI); the
   README's "engineering checklist" section.* Add, small first: (1) `pip-audit` in CI + Dependabot;
   (2) security headers `nosniff`, `Referrer-Policy`; (3) structured (JSON) logs; (4) a
   tested backup restore drill (disaster recovery). Then maybe: (5) Claude API cost per
   day; (6) OpenAPI docs for the JSON API, version tags + changelog; (7) TalkBack labels in
   the app; (8) a `/security-review` pass written up; (9) Docker. And a README section that
   maps the common checklist to real files: what is there (Tailscale login per account,
   CSRF/CSP/X-Frame-Options, `query_only` GETs, migrations, indexes, backups, e2e +
   performance tests in CI, worker queue, timers, pydantic, upload limits, polite fetching,
   OnFailure alerts) and what is left out on purpose and why (no passwords: Tailscale
   identity; no SSRF: add-job takes text; one server + SQLite: no load balancing,
   replicas, CDN, gateway, tracing). Verify each claim in the code before writing it.
14. **Testers on iPhone** (the author, 2026-11-14; to come back to): friends with iPhones
   test the web app (no Mac, so no iOS app). Share the Asus with them in Tailscale
   (machine sharing, not the whole tailnet); first check with one tester that
   `Tailscale-User-Login` arrives for a shared-in user. Then `job-finder account login`
   per tester, Safari → Add to Home Screen, Filters filled first. Before many: a daily
   limit on Claude work per account (cost). *Done 2026-11-17: `docs/plan-daily-limit.md`
   (schema 19). Changed 2026-11-17: the web app catches up with Android, design
   `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`.* No notifications on the web app.
   The web app stays the prototype (the author, 2026-11-14): testers only give a review,
   no catching up with Android. A real iPhone app, if ever, is a proper iOS app.

Phases 1–7 are done (`design.md` §9, as originally numbered). These replace `design.md`'s
phases 8–11. Every phase follows the usual rules: its own plan, test-first, all five checks,
and a summary before each commit.

### Phase 8: sources behind adapters

- **8a. Adapter refactor, then email alerts.**
  1. **First step, before any new source:** the registry, `sources.toml`, the terms status,
     the run-log record, and the profession.hu collector moved into an adapter with
     **unchanged behaviour**. The existing tests pass unchanged, and a collect run gives the
     same postings as before. *Done 2026-10-20 (`docs/plan-phase-8a-1.md`), deployed (runs #10, #11 ok);
     the run-log record moved to step 2 (its migration would break `test_db.py`'s
     schema-4 pin).*
  2. The IMAP email-alert adapter (profession.hu alerts first, then others that offer them).
     Includes the open point on ad pages (§4.2), and the run-log record of which adapters
     ran under which terms status (migration 0005).
     *Done 2026-10-21 (`docs/plan-phase-8a-2.md`), deployed (run #13); the place/salary
     rule (`_block_fields`) was written by the author. DKIM after forwarding: passes
     (checked 2026-10-23).*
  3. Then the author reconsiders whether the profession.hu adapter stays on.
- **8b.** ATS API adapters (Greenhouse, Lever, Workable) + **cross-source dedup** (the first
  time two different sites can hold the same job).
  *Planned 2026-10-21 (`docs/plan-phase-8b.md`): Greenhouse, Lever, Workable and
  Teamtailor. Not built: SmartRecruiters (its robots.txt allows only LinkedInBot) and
  Recruitee (a company-only token from 2027-02). Personio comes later. Boards to follow
  and a place filter are set per profile in `sources.toml`; the filter runs for every
  source before storing. Workday/SuccessFactors shared-service centres aren't covered:
  they have no public jobs API for third parties.*
  *Built and deployed 2026-10-21 (schema 6; run #14: 194 new, 1317 outside the place
  filter, 113 ads from the feed). `place_verdict()`
  (what the filter keeps) was written by the author. Same job on a site and a board →
  one posting, the board's canonical; a swipe covers the whole duplicate group. Known
  miss: an English board title against a Hungarian site title stays two cards.*

### Not tech-specific (the author's rule, 2026-10-21)

The app is for anyone in any field. The author looks for tech jobs, but nothing in the
code may assume that. The ranker, matching, preference groups, card fallback and web app
are already field-neutral. These parts lean towards IT and need to change before another
field (accounting or marketing, say) works as well. **Items 1 and 2 built (2026-11-17, `extract-v7`; the re-read and non-IT fact checks on the
Asus still to do,
`docs/superpowers/plans/2026-11-17-ad-reading-any-field.md`):** examples from several
fields, "skills, tools and methods", and `qualifications_required`/`_preferred`
(certificates, licences) shown under Requirements. Item 3 is covered by the Filters form
filled from the CV. A certificate-only `education` level was not added: a named licence
goes in qualifications.

1. **Extraction prompt (`extract/ai.py`):**
   - The examples are IT-only: skills "Linux, Active Directory, ITIL"; job types
     "rendszergazda, helpdesk munkatárs". The model copies its examples. Use examples from
     several fields, or none.
   - "An ad from a Hungarian job site" is no longer true for ATS ads, which are often in
     English from international employers.
2. **Facts schema (`extract/facts.py`):**
   - Skills are described as "tools, technologies and skills", which reads as tech. Make
     it "skills, tools, methods".
   - There is no field for **qualifications and licences**, though many fields hinge on
     them: accounting (mérlegképes könyvelő, ACCA), driving licence ("B kategória") for
     field and sales jobs, healthcare and trade licences.
   - `education` (none / secondary / vocational / degree) can't say "a specific
     certificate".
   - Marketing ads ask for a **portfolio** and tools (Google Ads, Meta Ads): those fit
     "skills" once the examples are neutral.
3. **Example profile:** `init --example` loads only the IT support profile and IT
   `EXAMPLE_KEYWORDS`. Other fields need either one example profile per field or, better,
   9d's draft profile from the CV.
4. **Board lists** are profile config, never code (8b). The author's Technical profile
   follows IT employers. A GRC profile might follow Big4 firms and banks, an accountant
   other firms. The adapters don't change.
5. **Cross-source dedup** matches titles word for word, so it works within one language
   only; a field whose ads mix Hungarian and English titles sees more doubles. *(The
   detail view's "Open on profession.hu" link text was site-specific; since 8b it names
   the ad's own host.)*
- **8c.** Aggregator APIs (Jooble, Careerjet), after their terms are read. Read jobline.hu's
  current terms too, and ask NFSZ about data.
- **8d.** Share-to-app (the PWA as a share target, sharing the ad text).

### Ranking tuning (from run #14, 2026-10-21)

The first run with the job boards ranked well at the top (Veeva via Lever), but showed two
gaps. Neither is planned yet.

1. **Profiles need a field/role rule.** "Junior Payroll Specialist" reached +9 in the
   author's Technical profile: "entry level" and "junior" score in any field, and nothing
   in the profile says which field it is for. A profile should name its field or roles,
   so an ad from another field drops (or sinks) however junior it is. It must stay
   field-neutral (§ "Not tech-specific"): the rule is profile config, written by the user
   or drafted from the CV in 9d, never an IT list in code. Fits 9a (several profiles),
   where each profile needs it anyway.
2. **Ad-age penalty.** Ads posted in 2022 ranked high: some boards keep old ads open for
   years. `postings.posted_on` is there (and `first_seen` when it is missing); a penalty
   that grows with age, or a cut-off, would sink them. Open: how old is too old, and
   whether an evergreen ad ("always hiring") deserves the penalty at all.

### Small open items (2026-10-22)

Each is too small for its own phase; fix one when it is next to other work.

1. ~~**#146 (Shenzhen, China) got past the place filter.**~~ *Fixed 2026-11-11: Greenhouse
   and Teamtailor give text only, and `countries_in()` knew no country outside the EU, UK,
   US and Canada, so "China" left it "unclear" (kept). `place_verdict()` was right; the
   country list now covers the rest of Europe and the countries ATS boards often name.*
2. ~~**`ranked --hidden` doesn't print reason lines.**~~ *Checked 2026-10-23 (R3): it
   does, the same loop prints both piles; `test_ranked_hidden_lists_hide_reason` covers it.*
3. ~~**"developer role" rule vs the "software development" family.**~~ *Decided
   2026-11-12: the job types decide (developer jobs are wanted exactly when "software
   development" is in Filters). The keyword rule (−3, which cancelled the family's +3)
   is disabled on the Asus (#15) and goes out of `my-preferences.toml` there.*
4. ~~**Phone: a list view** to see more than the top card.~~ *Done: List on the web
   (restyle), and the Android Feed has a list.*
5. ~~**Backups are 644, should be 600.**~~ *Fixed 2026-11-11: `backup_database()` creates
   the file as 600 before SQLite writes it.*
6. ~~**`ranked | head` prints a BrokenPipeError.**~~ *Fixed 2026-11-11: the entry point
   (`job_finder/__init__.py`) exits quietly on a closed pipe.*
7. ~~**The 30-day "old ad" step:** watch it with real swipes (`swipes --mismatches`); if
   liked ads 30–60 days old get pushed down, move the first step to 45–60 days.~~
   *Closed 2026-11-16 by the author: no problem seen; they will raise it if one shows.*
8. ~~**A `weekly_hours` fact** for part-time hourly jobs.~~ *Done 2026-11-15, grown into
   a pay setting (`docs/plan-pay-period.md`): `extract-v6` reads the weekly hours, and
   every salary shows per hour, week, month or year as the profile picks (Me → Pay, the
   phone's Settings), marked ≈ when worked out.*
9. ~~**Feed requests at the same time slow each other down far too much**~~ (found by the
   load test, 2026-11-11, `tests/performance/locustfile.py`). *Fixed 2026-11-11: Python's
   sqlite3 lets go of the GIL on every row and takes it back, so feeds read in threads at
   once fought over it on each row (processes and one long query scaled fine). The web app
   now ranks one feed at a time (a lock around `ranked_jobs`). Load test, 10,000 jobs:
   4 phones 13 s → 1.3 s average; 20 phones now all finish (10.6 s, a queue: the server
   ranks about 1.3 feeds a second). More than that needs a faster feed or a cache.*
10. ~~**Approved CVs in the file picker's "Recent" view**~~ (the author's wish, 2026-11-11).
    *Done 2026-11-15 (app `1023a62`, checked on the phone): the root sets
    `FLAG_SUPPORTS_RECENTS` and `FLAG_LOCAL_ONLY` (the picker asks only local roots for
    recent files), and `queryRecentDocuments()` gives `recentFiles()`: dated CVs only,
    newest first, at most 10.*
11. ~~**CV links, the deferred minors** (final review, 2026-11-11): edge links pass or
    print oddly (`https:x.hu`, `https://` with no host, `//x`, `HTTPS://` not stripped
    for display); `ongoing()` trusts the import to put a lone year in `end` (an import
    prompt line could say so).~~ *Fixed 2026-11-16: a link needs `//` after its scheme
    and a site with a dot (`_web_url()`); `display_url()` strips the front in any case;
    `cv-import-v4` puts a school's lone year in `end` and marks it unsure.*
12. **Approved CVs in the file picker: names and the profession.hu upload** (the author,
    2026-11-15). *Done 2026-11-15 (`feat/picker-cv`, `fix/picker-date`, both repos).*
    - **Names:** decided: "<job title> - <company>.pdf" (`pdf_filename()`), each part
      cut to 40 characters at a word (`shorten()`); the person's name is gone from it.
      The picker and the employer see the same name.
    - **Upload:** Chrome stopped it with `net::ERR_UPLOAD_FILE_CHANGED` (seen by
      watching the profession.hu tab over USB with the DevTools protocol; Logcat and the
      page showed nothing). Chrome notes a picked file's modification time and checks it
      when the upload starts; `openDocument()` wrote a fresh copy, dated "now", on every
      open. Fix (app `c695f8f`): the copy carries the CV's approval time (`approved_at`,
      also the row's `COLUMN_LAST_MODIFIED`), and each open gets its own temp file
      (Chrome opens a picked file twice at once; the shared `<id>.pdf` was rewritten
      under the first reader). The row also gained `COLUMN_SIZE` (`pdf_size`). Checked
      on the phone 2026-11-15: the upload goes through.

### Phase 9: profiles, and CV → master CV → draft profile

- **9a. Several profiles:**
  - `users` table;
  - "found by" links;
  - feed switcher;
  - the shared-ad rules (§3.3), with the "also in" tag and group undo;
  - `job-finder compare` (§3.4);
  - the technical and GRC profiles set up from TOML.
- **9b. Request rows + worker unit** (§3.5), with the cost cap. Built here because the CV
  import is its first job.
- **9c. CV import:**
  - The existing HU/EN CVs go to a structured master CV.
  - Review once, with only the low-confidence fields highlighted.
  - The second language is generated once and skimmed once.
  - Plain-words updates.
- **9d. Draft profile from the CV:** suggested saved searches and preferences, **active
  immediately** with sensible defaults, then tuned by swiping.
  - *Idea (2026-10-21):* it also suggests **companies to follow** in the user's field, the
    way 9e suggests alerts. These are employers with a public ATS board (8b) that hire for
    that field around the user's places. Each suggestion shows the ATS, the board name and
    how many jobs it has in the profile's places, and the user picks which to follow. It
    only checks boards it suggests: one list request each, never a crawl of an ATS.
- **9e. Suggested job alerts per profile** *(idea, 2026-10-21)*. With the email source,
  **the alerts are the net and the profiles are the sorting**: the alerts on each site
  catch broadly, and each profile's preferences rank what they catch. So when a profile is
  created (from the CV in 9d, or by hand), the app suggests the alerts to set up on each
  email-alert site: a short list of broad keywords for that profile, each with a link to the
  matching search on that site. The user opens the link and only clicks "save as alert".
  - The app builds the links but never opens them: the user's own browser does, which is
    the site used as intended. Each email-alert parser declares its site's search-URL
    pattern next to its `ALERT_PARSER`.
  - Keywords stay broad on purpose (e.g. "IT support", "helpdesk", not "junior L1 helpdesk
    Budapest"): a narrow alert misses jobs, and the ranking filters the rest.
  - A keyword that two profiles share is one alert, not two (collect once, rank per profile).

### Phase 10: one-tap tailored CV + cover letter (the headline)

*The tailored CV is done as 9c (`docs/plan-phase-9c-tailored-cv.md`); the cover letter
is later (that plan's "Not in this plan").*

- One tap on a saved job sends a request; the worker produces the tailored CV and cover
  letter in the ad's language.
- The review shows the changes highlighted, with one-tap approve and inline edit.
- The code post-check blocks invented facts.
- Rendered to PDF locally, with contact details inserted locally.
- Copy or download, the user applies themselves, then "mark applied" (it already exists)
  links the exact versions sent.

### Later (stage A)

- **11.** Application tracker: stages, history, follow-up reminders. Also (2026-10-23):
  **Compare two jobs** side by side, line by line (salary, basis, experience, languages,
  education, work mode, place, posted), for when two applications both lead to an
  interview; mocked up while planning R5 (`docs/plan-restyle.md`, decision 7). An idea to
  check first: reading employers' replies from email ("the employer viewed your
  application", a reply from `info@`) to move a job's stage, and a single job offer from
  `profession@` as a feed card. The hard part is matching a reply to an Applied posting
  (it often names only the company). It touches private mail, so it needs its own plan;
  since 2026-10-27 the alerts inbox skips those emails quietly and leaves them there
  (`docs/plan-phase-8a-2.md`).
- **12.** README / portfolio polish: architecture, the sources and their terms status, the
  limitations, a stage C summary pointing to this document, and no real ad data.
  Before going public, also replace the author's real alert names and topics in
  `tests/fixtures/alerts/` and `docs/plan-phase-8a-2.md` (see that plan's "Later" list).
- **Stage B**, only if wanted: the §7.2 items first, then testers as users. *(My call: each
  tester joins via Tailscale node sharing and their login maps to their own user. The cost
  cap becomes per user.)*

## 9. Calls made without a discussion (to check)

- A profile's feed = the postings found by its own searches or alerts (§3.2).
- A hidden ad in the other profile gets no decision there (§3.3).
- The AI cost cap: monthly, in the config, enforced by the worker (§3.5).
- The worker is built in phase 9b, before the CV import, not in phase 10.
- Stage B access via Tailscale node sharing (§8).
- Email-alert postings of profession.hu reuse source `profession.hu` and its ad id (§4.2).
