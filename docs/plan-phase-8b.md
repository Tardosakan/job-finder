# Phase 8b: ATS job boards + cross-source dedup — Implementation Plan

Date: 2026-10-21 · Spec: `docs/roadmap.md` §4.1, §4.2 (item 2), §5 ("Source adapters +
cross-site dedup"), §8 (8b). Builds on `docs/plan-phase-8a-1.md` (adapters, `sources.toml`)
and `docs/plan-phase-8a-2.md` (collectors without searches, text without a page).

*Naming:* the author called this "8a step 3". In the roadmap, 8a step 3 is the author's
decision on the profession.hu adapter, which waits for the DKIM check on the first
forwarded alert. That decision stays open and is not part of this plan.

**Goal:** follow companies' own job boards on four ATSs (Greenhouse, Lever, Workable,
Teamtailor) through their public, documented endpoints. Each **profile** lists the boards
it follows and **where its person wants to work** in `sources.toml`. Every source's cards
pass that place filter **before they are stored**, so no job outside it costs an AI read.
The same job found on two sites becomes one posting (cross-source dedup).

**Not tech-specific (the author's rule, 2026-10-21):** the adapters and the filter know
nothing about any field. Which companies to follow is profile config, never code. The
author's Technical profile is seeded with the IT employers below. A GRC profile could
follow Big4 firms and banks later, and an accountant's profile would list other companies.
The code doesn't change for any of them.

**Architecture:** one module per ATS (`sources/greenhouse.py`, `lever.py`, `workable.py`,
`teamtailor.py`), each with its own `ADAPTER` and terms status, so each can be deleted on
its own. They share `sources/ats.py` (the per-board loop, outcomes, the board list), which
is not an adapter. The ATS feeds carry the full ad text, so **no ad page is ever fetched**:
the text rides on the card (`feed_text`), and `enrich` turns it into the ad's
`posting_details` row with the same card rules as pages. Places go through
`sources/places.py`: each adapter states what it knows about a job's place (countries,
place text, remote or not), and `place_verdict()` gives keep / drop / unclear for a
profile.

**Tech:** `httpx` through the existing `PoliteFetcher` (one shared fetcher, ≥ 5 s between
requests), BeautifulSoup for HTML → text (already a dependency). **New dependency:**
`defusedxml`, for Teamtailor's RSS (the stdlib XML parser shouldn't read untrusted XML).

## What the research found (2026-10-21)

Only documentation and robots.txt were read, plus **one list request per board** for the
board check below (the project's honest user-agent, ≥ 1.2 s apart). I'm not a lawyer; this
records what the documents say.

| ATS | Public route | Auth | robots.txt (API host) | Terms / intended use | Verdict |
|---|---|---|---|---|---|
| **Greenhouse** | `boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true` | none for GET ("Job Board data is publicly available") | only `/embed/` disallowed | Documented Job Board API; no usage limits stated for GET | **build** |
| **Lever** | `api.lever.co/v0/postings/{board}?mode=json` (EU: `api.eu.lever.co`) | none for GET | `Allow: /`, `Crawl-delay: 1` | Documented Postings API; "published postings are public and may be scraped by third parties" | **build** |
| **Workable** | `apply.workable.com/api/v1/widget/accounts/{board}?details=true` (the help center's `www.workable.com/api/accounts/…` redirects here) | none | nothing disallowed; `Content-Signal: ai-input=yes, ai-train=no` | Workable's own help center offers it for "the list of your published jobs"; less formal than the two above. Reading ads into an AI is `ai-input`, allowed; we never train | **build** |
| **Teamtailor** | `{board}.teamtailor.com/jobs.rss` (`offset`, `per_page`; 100 by default) | none | — | Official RSS feed "for sharing job data with other systems and promotion channels"; "all feed data is publicly available" | **build** |
| Personio | `{board}.jobs.personio.de/xml` | none | — | Official XML feed for job boards, turned on by the company | **later:** no Budapest employer found to test against. One more module once there is one |
| SmartRecruiters | `api.smartrecruiters.com/v1/companies/{id}/postings` | none | **`User-agent: * Disallow: /`**, only `LinkedInBot` allowed | Documented, but robots.txt says it's for partners | **don't build** (Bosch and others use it) |
| Recruitee | `{board}.recruitee.com/api/offers` | **token required from 2027-02-10**, made by a user *inside* the company | — | Company-only access | **don't build** |

**Not covered: the big shared-service centres.** Most large Budapest employers hire
through enterprise ATSs: Workday (BlackRock, Morgan Stanley and others), SAP
SuccessFactors (SAP, Deutsche Telekom IT Solutions), Oracle/Taleo (Citi), Avature, or
their own sites (EPAM). None of these offers a **documented public jobs API for third
parties**. Workday career sites load from an internal JSON endpoint (`/wday/cxs/…`), but
calling it would be scraping an undocumented interface, which is the thing this project
stopped doing. So these employers reach the app only through job-site alert emails (8a.2,
e.g. their ads on profession.hu) and, later, share-to-app (8d). The yield table below
should be read with that in mind: the ATS route finds the smaller and international
employers.

**Boards found (one list request each, 2026-10-21).** ~95 guessed names of Budapest
employers were tried. These exist and have jobs in Hungary:

| ATS | Board | All jobs | In Hungary | E.g. |
|---|---|---|---|---|
| Lever | `veeva` | 929 | 27 | Associate (Technical) Consultant, entry level |
| Lever | `zocks` | 22 | 15 | AI Automation Intern; senior engineers |
| Lever | `aleph` | 107 | 4 | Google Ads sales, compliance |
| Lever | `kinsta` | 3 | 2 | |
| Greenhouse | `formlabs` | 242 | 29 | customer service (languages), engineering |
| Greenhouse | `wolt` | 204 | 21 | shop staff (Hungarian titles), account managers |
| Greenhouse | `gravity` | 3 | 3 | Technical Support Engineer Tier 3 (Taboola's Budapest unit; `taboola` lists the same jobs, so follow one only) |
| Workable | `mito` | 7 | 7 | agency roles |
| Teamtailor | `lensa` | 3 | 3 | data engineers |

About 110 jobs in Hungary out of ~1,500 across these boards. That's why the place filter
has to run before storing. Wolt's shop jobs are a useful test that nothing here is
IT-specific.

## Global constraints

- One migration, `0006_boards.sql` (schema 6). `test_db.py`'s pin 5 → 6 is the one
  existing test edited. All other existing tests stay unedited, apart from the ones Task 6
  names for the swipe-group change.
- **Fixtures are invented**, shaped like the real responses (field names and nesting from
  the 2026-10-21 samples): invented companies (`Example Kft.`), titles and ids. Real ads
  never go into the repo. The samples stay in the scratchpad.
- **No ad page is fetched** for an ATS posting: the feed is the ad. One list request per
  board per run (Teamtailor: one per 100 jobs).
- The place filter runs for **every** source, before `upsert_cards`, so a dropped job is
  never stored, fetched or read by the AI. With the defaults, profession.hu and email
  cards are all kept (their adapters state country `HU`), so today's behaviour is
  unchanged.
- Nothing ATS-specific outside `sources/`. No field-specific word anywhere in the new code.
- Don't deploy. The deploy note goes in Task 8 and is not run.

## Decisions

**The author's (2026-10-21):**

1. Boards to follow belong to a profile, in `sources.toml`, not in code.
2. The place filter belongs to the profile (where its person wants to work). It works
   without any setup: the default keeps Budapest / Hungary. It applies to every source.
3. Remote jobs are kept only when their region includes Hungary, the EU or EMEA
   ("Remote - US" is out). If the region is unclear, keep the job and **mark it**, so the
   ranking or the author can judge.
4. The filter runs before storing and before any AI read.
5. A warning when a board has had no jobs for a while (see decision 12 for the reworked
   version).
6. Note the shared-service centres that aren't covered, and why (above).

**Mine, to check:**

7. **Config shape:**
   ```toml
   [profiles.default]                 # a profile's own settings; the name as in the DB
   countries = ["HU"]                 # default; ISO codes
   remote_regions = ["EU", "EMEA", "Europe"]   # default; plus the countries above
   [profiles.default.follow]
   greenhouse = ["formlabs", "wolt", "gravity"]
   lever = ["veeva", "zocks", "aleph", { board = "kinsta", company = "Kinsta" }]
   workable = ["mito"]
   teamtailor = ["lensa"]
   ```
   - Today the DB has one profile, `default`, which **is** your Technical profile. Named
     profiles come in 9a. Until then, a `[profiles.<other>]` table is a config error
     ("no profile named …; more profiles come in phase 9a").
   - With no `[profiles.*]` table at all, the defaults apply and nothing is followed.
   - Following a board on an ATS turns that adapter on. `[sources.lever] enabled = false`
     turns it off again. A `[sources.<ats>]` table is optional, since these adapters have
     no settings of their own.
   - The collector reads the **union** of all profiles' boards. A card is kept when **any**
     profile's filter keeps it (collect once, rank per profile).
8. **The default is country-level:** `countries = ["HU"]` means "Hungary, Budapest
   included". The finer "Budapest + Pest" rule stays in the ranking, where it is today
   (the example profile's "outside Budapest and Pest" hide rule). Reason: the filter is a
   cost guard and can't be undone (a dropped job is never stored), so it stays coarse.
   *Your call* if you'd rather the default be Budapest only.
9. **What the filter reads.** Each adapter fills `JobCard.place = CardPlace(countries,
   text, remote)`:
   - Lever: `country` (an ISO code) and `workplaceType`.
   - Workable: `locations[].countryCode` and `telecommuting`.
   - Teamtailor: `tt:country` (a name, mapped to a code) and `remoteStatus`.
   - Greenhouse: only the `location.name` and `offices[].location` text, so countries are
     read from that text.
   - profession.hu cards and email cards: `countries = {"HU"}`, because the site is
     Hungarian.

   Region words: "Europe" counts like EU/EMEA, and "Worldwide"/"Anywhere"/"Global" count
   as including Hungary.
10. **The ATS's own posting is canonical** in a cross-source pair. It has the employer's
    full text and clean terms, while a profession.hu posting may have only alert text.
    Otherwise the first seen stays canonical. Dedup runs at the start of `enrich` (as
    `mark_reposts` does today), so the duplicate is never read by the AI.
11. **Cross-source match** = same normalised company + same folded title + overlapping
    place (same settlement, or either one remote or unknown), with **both postings live**
    (seen in the last 7 days). There's no posting-date window, because ATS jobs stay up
    for months while a site repost is new.
    - Company normalising: casefold, drop legal forms (`kft`, `zrt`, `nyrt`, `bt`, `ltd`,
      `gmbh`, `inc`, `llc`, `plc`, `sa`) and country words (`hungary`, `magyarország`),
      drop punctuation. Then one name's words must be the start of the other's ("Gravity"
      ~ "Gravity R&D Zrt.").
    - **Known miss:** an English ATS title against a Hungarian site title isn't matched.
      You see the job twice, which is better than merging two different jobs.
12. **The "no jobs" warning is generic**, for every ATS, not only Workable. On
    `apply.workable.com`, Workable answers 404 for an unknown board, the same as
    Greenhouse and Lever. So:
    - an unknown board is an outcome error at once: "board 'x' not found on lever: check
      sources.toml";
    - a board with **0 jobs in every run of the last 14 days** (from `run_searches`, at
      least 3 runs) warns: "no jobs on teamtailor/lensa for 14 days: check the name or
      unfollow". This catches a company that moved to another ATS and left an empty board.
13. **Swipes cover a duplicate group.** Today a swipe sits on one posting id. If that
    posting later becomes a duplicate (or its repost is promoted), the canonical one shows
    up in the feed again. That's an existing gap, and cross-source dedup makes it common.
    From now on a decision on any posting in a group counts for the group: the feed leaves
    out a canonical whose duplicate was swiped, and the reverse.
14. **"Region unclear" is a posting fact.** It's stored as `postings.place_unclear`,
    usable in preferences as `field = "place_unclear"`, and shown on the card as "Remote ·
    region not stated". The example profile gets one `push_down` rule (weight 1) for it.
15. **ATS card mapping** (all four): `source` = the ATS name; `source_id` =
    `"<board>:<job id>"` (Workable shortcodes and Teamtailor guids are only unique per
    account); `url` = the job's public page (`absolute_url`, `hostedUrl`, `url`, `link`);
    `company` = config `company`, else the feed's own name (Greenhouse `company_name`,
    Workable `name`, Teamtailor channel `title`), else the board name; `location` = the
    place text; `categories` = department/team; `employment` = commitment/employment
    type; `posted_on` = first published (Greenhouse `first_published`, Lever `createdAt`,
    Workable `published_on`, Teamtailor `pubDate`); `feed_text` = the description as
    plain text. Greenhouse `content` is HTML-escaped HTML: unescape, then convert. Lever:
    `descriptionPlain` + each `lists[]` heading and items + `additionalPlain`.
16. **Lever EU:** try `api.lever.co`, and on a 404 try `api.eu.lever.co` once. The run log
    keyword shows which one answered (`eu:veeva`).
17. **Terms statuses**:
    - Greenhouse: `"official public API"`;
    - Lever: `"official public API"`;
    - Workable: `"public endpoint (Workable help center)"`;
    - Teamtailor: `"official public RSS feed"`.

    None is forbidden. Each `Terms.url` points at the page cited above.
18. **No prompt change** in this phase (the author's instruction), so no `PROMPT_VERSION`
    bump. The prompt's "an ad from a Hungarian job site" is now inaccurate for ATS ads.
    It's listed with the other field-bias items in the roadmap (§8, "Not tech-specific").

## Review focus

1. A board with 900 jobs, 27 in Hungary → 27 postings stored, `cards_outside = 873` in
   the run log, 0 AI reads for the rest (Task 5 `test_outside_jobs_are_never_stored`).
2. "Remote - US" dropped, "Remote - EMEA" kept, plain "Remote" kept and marked
   (Task 1 table test; Task 7 shows the mark).
3. profession.hu and email cards pass the default filter unchanged: a profession run gives
   the same postings as before (Task 5 `test_default_filter_keeps_profession_cards`).
4. The same job on profession.hu and Greenhouse → one feed card (the Greenhouse one), and a
   swipe on either hides both (Task 6).
5. A misspelt board → an error outcome naming the board and `sources.toml`, and the other
   boards still run (Task 4).
6. A followed board with an ATS turned off (`enabled = false`) → its boards are not
   requested, and the run is not "check sources.toml" failed when other sources ran.

---

### Task 0: Fixtures

**Files:** `tests/fixtures/ats/greenhouse_jobs.json`, `lever_postings.json`,
`workable_account.json`, `teamtailor_jobs.rss`, `README.md` (invented, how they were
shaped).

- Each has 4–5 jobs: one in Budapest (on-site/hybrid), one abroad, one "Remote - US" (or
  the ATS's equivalent: Lever `country = "US"`, `workplaceType = "remote"`), one "Remote -
  EMEA", and one plain "Remote" with no region. Greenhouse `content` is entity-escaped.
  Teamtailor has the `tt:` namespace.
- [ ] Commit `test: invented ATS feed fixtures`.

### Task 1: Places

**Files:** create `sources/places.py`, `sources/text.py` (HTML → lines, moved from
`profession_ad._description_text`, which then imports it; behaviour unchanged); modify
`sources/base.py`; test `tests/test_places.py` (new).

**Interfaces (produces):**
- `places.CardPlace(countries: frozenset[str], text: str, remote: bool | None)` (frozen).
- `places.PlaceRule(countries: frozenset[str], remote_regions: tuple[str, ...])`;
  `DEFAULT_RULE = PlaceRule({"HU"}, ("EU", "EMEA", "Europe"))`.
- `places.countries_in(text: str) -> frozenset[str]`: country names and codes found in
  place text ("Budapest, Hungary" → `{"HU"}`; also `Magyarország`). The table covers EU
  members, the UK, the US and Canada, plus "Budapest" → HU.
- `places.place_verdict(place: CardPlace | None, rule: PlaceRule) -> Literal["keep",
  "drop", "unclear"]`: **your piece** (below).
- `places.keep(place, rules: Sequence[PlaceRule]) -> tuple[bool, bool]`: (kept,
  unclear). Kept if any rule keeps it, unclear only if no rule gives a plain keep.
- `JobCard` gains `place: CardPlace | None = None` and `feed_text: str | None = None`.
- [ ] Tests first, red: `test_place_verdict` (parametrised table: Budapest HU on-site → keep;
  Vienna AT → drop; Remote US → drop; Remote EMEA → keep; Remote Europe → keep; Remote
  Worldwide → keep; plain Remote → unclear; no place at all → unclear; Remote "Germany,
  Hungary" → keep), `test_countries_in`, `test_text_moved_unchanged` (profession_ad's
  existing tests pass as they are).
- [ ] Implement; green; checks clean. Commit `feat(sources): card places and the place filter`.

### Task 2: Profiles in `sources.toml`

**Files:** modify `sources/registry.py`; test `tests/test_profiles_config.py` (new).

**Interfaces (produces):**
- `registry.Board(ats: str, board: str, company: str | None)` (frozen).
- `registry.ProfileConfig(name: str, rule: PlaceRule, follow: tuple[Board, ...])`.
- `registry.load_config(path, specs) -> SourceConfig` with `.sources` (today's dict,
  unchanged) and `.profiles: dict[str, ProfileConfig]`. `load_source_config` stays and
  returns `.sources`, so step 1's tests are untouched.
- An ATS followed by any profile counts as enabled unless its table says
  `enabled = false`. Its build settings get `boards` = the union of the followed
  `Board`s (sorted, de-duplicated).
- Errors (`SourceConfigError`): unknown ATS under `follow`; a board that isn't a string or
  `{board, company}`; a country that isn't two capital letters; an unknown key in
  `[profiles.x]`. The CLI checks the profile names against the DB (only `default` today).
- [ ] Tests first, red: `test_no_profiles_table_means_defaults`,
  `test_follow_turns_the_ats_on`, `test_enabled_false_wins_over_follow`,
  `test_boards_are_the_union_of_profiles`, `test_bad_board_entry_is_an_error`,
  `test_unknown_profile_is_an_error` (CLI level), `test_example_file_parses` (existing,
  still passes).
- [ ] Implement; green; checks clean. Commit `feat(sources): profiles follow boards and set places in sources.toml`.

### Task 3: Migration 0006 and storage

**Files:** create `db/migrations/0006_boards.sql`; modify `db/postings.py`, `db/runs.py`,
`tests/test_db.py` (pin only); test `tests/test_board_storage.py` (new).

- Migration: `postings.feed_text TEXT`, `postings.place_unclear INTEGER NOT NULL DEFAULT 0`,
  `run_searches.cards_outside INTEGER NOT NULL DEFAULT 0`.
- `upsert_cards(..., unclear: Collection[tuple[str, str]] = ())` stores `feed_text`
  (overwrites; it is the source's own current text) and `place_unclear`.
  `record_search(..., cards_outside=0)`.
- [ ] Tests first, red: `test_feed_text_stored_and_updated`, `test_place_unclear_stored`,
  `test_cards_outside_recorded`.
- [ ] Implement; green; checks clean. Commit `feat(db): feed text, place mark, outside count (schema 6)`.

### Task 4: The ATS adapters

**Files:** create `sources/ats.py`, `sources/greenhouse.py`, `sources/lever.py`,
`sources/workable.py`, `sources/teamtailor.py`; `uv add defusedxml`; tests
`tests/test_ats.py`, one `tests/test_<ats>.py` each (new, a `FakeFetcher` over the fixtures).

**Interfaces (produces):**
- `ats.BoardCollector(name, boards: Sequence[Board], read_board: Callable[[PoliteFetcher,
  Board], list[JobCard]], fetcher)`: `searched = False`, `collect([])` yields one
  `SearchOutcome` per board (`keyword` = board name, `pages_fetched` = requests made).
  On 404: `no_results = False`, `error = "board 'x' not found on <ats>: check sources.toml"`.
  On 403/429: `blocked`, then stop that ATS for the run. On `FetchError`: `error`, next board.
- Each module: `read_board(fetcher, board) -> list[JobCard]` (raises `BoardNotFound`), and
  `ADAPTER` (settings `{"boards"}`, filled by Task 2; terms per decision 17).
- [ ] Tests first, red, per ATS: `test_cards_from_fixture` (ids, urls, company, place,
  posted_on, feed_text has no HTML tags or entities), `test_unknown_board_is_an_error`,
  Lever `test_eu_fallback_on_404`, Teamtailor `test_pages_past_100` and
  `test_entities_are_not_resolved` (defusedxml refuses a `<!ENTITY>`); in `test_ats.py`:
  `test_one_outcome_per_board`, `test_blocked_stops_the_ats`,
  `test_ats_modules_import_no_other_adapter` (extend step 1's AST test to these modules).
- [ ] Implement; green; checks clean. Commit `feat(sources): Greenhouse, Lever, Workable and Teamtailor boards`.

### Task 5: Pipeline: the place filter for every source, the quiet-board warning

**Files:** modify `pipeline.py`, `health.py`, `cli.py`, and the profession and email
adapters (state `CardPlace({"HU"}, location, remote)` on their cards); test
`tests/test_place_pipeline.py` (new).

- Before `upsert_cards`, `places.keep(card.place, rules)` for each card. Dropped cards are
  counted in `cards_outside`, and unclear ones are passed as `unclear`. `rules` = every
  configured profile's rule (default rule when none).
- `health.quiet_boards(conn, today, days=14, min_runs=3) -> list[Problem]` (warnings).
- [ ] Tests first, red: `test_outside_jobs_are_never_stored`,
  `test_default_filter_keeps_profession_cards`, `test_unclear_is_marked`,
  `test_any_profile_keeps`, `test_quiet_board_warns_after_14_days`,
  `test_new_board_is_not_quiet_yet`, `test_ats_run_records_terms` (run_sources).
- [ ] Implement; green; checks clean. Commit `feat(pipeline): place filter before storing; quiet-board warning`.

### Task 6: Enrich: feed text and cross-source dedup

**Files:** modify `enrich.py`, `db/details.py`, `db/postings.py` (`mark_duplicates`, which
keeps `mark_reposts` as its same-site part), `db/decisions.py` (`decided_posting_ids`
covers groups); tests `tests/test_enrich_feed.py`, `tests/test_cross_dedup.py` (new).

- `enrich`'s "text without a page" step also takes `feed_text` → `save_detail(origin="page")`
  with `structured` = place, employment, department (the AI's "Page data" block). Card
  rules are as for alert text: a card-hidden job is not read. Counted as `from feed: N`.
- `mark_duplicates`: same-site reposts as today, then cross-source pairs per decisions
  10–11.
- [ ] Tests first, red: `test_feed_text_goes_to_the_ai_without_a_request`,
  `test_card_hidden_feed_posting_is_not_read`, `test_cross_source_pair_is_one_posting`
  (profession first, Greenhouse later → Greenhouse canonical), `test_legal_forms_ignored`,
  `test_different_place_is_not_a_pair`, `test_closed_posting_is_not_paired`,
  `test_swipe_on_duplicate_hides_canonical` and the reverse.
- [ ] Implement; green; checks clean. Commit `feat(enrich): feed ads to the AI; cross-source dedup with group swipes`.

### Task 7: Ranking and display: "region not stated"

**Files:** modify `rank/prefs.py` (`place_unclear` as a bool field), `rank/ranker.py`
(read from the posting, not the facts), `web/display.py` + `_card.html`, the example
profile; tests in `tests/test_ranker.py`, `tests/test_display.py` (new cases only).
- [ ] Tests first, red: `test_place_unclear_preference`, `test_card_shows_region_not_stated`.
- [ ] Implement; green; checks clean. Commit `feat(rank,web): remote jobs with an unclear region are marked`.

### Task 8: Config, docs, summary

- [ ] `sources.example.toml`: a commented `[profiles.default]` with the defaults and one
  board per ATS as a **shape example only**, with a note that the boards a profile follows
  depend on its field.
- [ ] The author's seed (git-ignored `sources.toml`, written at deploy time, not
  committed): the boards table above, `gravity` and not `taboola`.
- [ ] `CLAUDE.md` (architecture: `ats.py`, the four adapters, `places.py`,
  `[profiles.*]`, schema 6, "Where we are"); `docs/roadmap.md` (§4.3 rows, §8 8b status,
  the field-bias list, 9d's companies idea).
- [ ] Deploy note in `docs/plan-deploy-asus.md` (not run): backup, pull, `uv sync --frozen`,
  `init` (5 → 6), restart web, add `[profiles.default]` to `sources.toml` **after** the
  pull (the older code refuses the unknown top-level key, the same lesson as 8a.2), one
  `collect` by hand outside 06:25–07:40, check `runs` shows one outcome per board and
  the outside counts.
- [ ] Summary to you, then commit `docs: phase 8b (ATS boards, cross-source dedup)`.

## Your piece (Task 1): `place_verdict`

This is the rule that decides what never reaches you, so it's worth getting right.
Inputs: what the ATS says about the place (`countries`, the free `text`, `remote` true /
false / unknown) and the profile's rule (its countries and its accepted remote regions).

The tests pin the cases above. What's open:
- **Which signal wins** when they disagree. For example, a Lever job with `country = "US"`
  whose text says "Remote - EMEA".
- **How strict a named region is.** Is "Remote - Germany" a drop for a Hungary profile? It
  names a country outside the rule and no region, and German remote contracts usually
  require living there.

Lean towards *unclear* and you see more noise but lose nothing. Lean towards *drop* and
the feed is cleaner, but a dropped job is never stored, so a wrong drop is silent.

**The author's answers (2026-10-21):**
- **When unsure, keep** (as *unclear*, so the job is marked).
- **The code and the text disagree** → keep if **either** one points to Hungary (a rule
  country) or an included region. Lever `country = "US"` with the text "Remote - EMEA"
  is kept.
- **A specific other country** ("Remote - Germany", with no rule country or region named)
  → **drop**.

Task 1's table test gets these cases: `test_place_verdict` adds "Remote - Germany" → drop
and Lever US + "Remote - EMEA" → keep.

## Deploy on the Asus (done 2026-10-21)

Outside 06:25–07:40, after the merge. **Order matters:** the old code stops on the
unknown top-level key `profiles` ("unknown top-level key(s) ['profiles']"), so the
`[profiles.default]` table goes into `sources.toml` only **after** the pull (the same
lesson as 8a.2). Schema 5 → 6 and the new dependency `defusedxml` (in `uv.lock`, so
`uv sync --frozen` installs it).

1. **One maintenance window:**
   ```
   $ cd /srv/job-finder
   $ sudo systemctl stop job-finder.timer job-finder-backup.timer job-finder-web
   $ uv run job-finder backup --dir /srv/job-finder-backups     # old code: schema 5
   $ git pull && uv sync --frozen && uv run pytest -q | tail -1
   $ uv run job-finder init                                      # schema 5 -> 6
   $ nano sources.toml                                           # add at the end:
   [profiles.default]
   countries = ["HU"]
   remote_regions = ["EU", "EMEA", "Europe"]

   [profiles.default.follow]
   greenhouse = ["formlabs", "wolt", "gravity"]   # gravity, not taboola: same jobs
   lever = ["veeva", "zocks", "aleph", { board = "kinsta", company = "Kinsta" }]
   workable = ["mito"]
   teamtailor = ["lensa"]
   $ sudo systemctl restart job-finder-web
   $ sudo systemctl start job-finder.timer job-finder-backup.timer
   ```
   Check `PRAGMA user_version` = 6, and that `load_config()` lists `email`, `greenhouse`,
   `lever`, `profession`, `teamtailor`, `workable` under `sources` and `default` under
   `profiles`. No unit file changes: `job-finder.service` has no network limit, and the
   web unit makes no outbound requests.
2. **Preferences** (optional): the example profile gained one rule, "remote, region not
   stated" (`push_down`, weight 1, `field = "place_unclear"`). To have it, add it to
   `my-preferences.toml` and run `uv run job-finder prefs import my-preferences.toml`.
3. **First run by hand**: `uv run job-finder collect`, then `uv run job-finder runs --limit 2`.
   - The run line shows `outside N` (about 1,400 of ~1,500 jobs).
   - The log (`logs/`) has one line per board, e.g. `lever 'veeva': 1 pages, 929 cards,
     902 outside, 27 new`. A Lever board on the EU host shows as `eu:<board>`.
   - A misspelt board is a warning "board 'x' not found on <ats>: check sources.toml";
     the other boards still run.
   - The enrich line shows `from feed: N` (the boards' ads, stored without any page
     request). The AI reads at most `max_details` ads per run, so the first ~110 board
     jobs may take more than one morning.
   - The phone: a plain "Remote" job shows "Remote · region not stated"; a job on both
     profession.hu and a board shows once, with the board's link.

Rollback: stop everything, restore the backup from step 1, take the `[profiles.*]`
tables out of `sources.toml`, `git checkout <previous commit>`, `uv sync --frozen`. The
backup is needed: `job-finder web` refuses any schema other than its own.

## Not in this step

- Personio (one module, once a Budapest board is known), SmartRecruiters and Recruitee
  (see the table).
- Prompt changes for other fields (roadmap §8, "Not tech-specific"), and "found by" per
  profile (9a).
- Suggesting boards to follow from a CV (9d, roadmap).
