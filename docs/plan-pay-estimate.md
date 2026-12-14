# Pay estimate from the job list and KSH — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** for an ad that states no pay, the Expected salary comes from found ads of the
same list job (when 5+ disagree with KSH by more than 15 %), else 85 % of the KSH average
for the job's FEOR code, else as today.

**Architecture:** data only in `data/jobs.toml` (an optional `feor` per job) and a new
`data/ksh_earnings.toml`; a small loader `ksh.py`; `apply_values.salary_ask()` gets the
KSH figure; `web/apply.py` finds the ad's list job and picks similar ads by it;
`db/extractions.pay_facts()` also returns the title. No AI, no migration.

**Tech Stack:** Python 3.12, tomllib, FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-12-14-pay-estimate-ksh-design.md`

## Global Constraints

- `KSH_SHARE = 0.85`, `KSH_TOLERANCE = 0.15`, `MIN_SIMILAR = 5` (exists), 180 days
  (exists), rounding up to 10 000 (exists).
- KSH source: STADAT 20.1.1.52, year 2025, typed by hand; never fetched at run time.
- Nothing in code names an occupation; codes and figures are data.
- `web` imports stay web-safe (`jobs.py`, `ksh.py`, `apply_values.py` are plain data/pure).
- Note copy: en `85% of the KSH average for {job} ({year})`,
  hu `A KSH {job} átlagkeresetének 85%-a ({year})`; `{job}` in the UI language
  (`jobs.job_name`).

## Review Focus

1. A list job with a `feor` code that has no KSH entry: step 2 skipped, no crash.
2. An ad whose title matches no list job: today's behaviour exactly.
3. An ad matching several list jobs: the account's picked jobs win, in pick order.
4. Found ads within ±15 % of the KSH figure: KSH is used, the note says KSH.
5. A job with fewer than 5 same-job ads with pay and no `feor`: today's fallback chain.

---

### Task 1: The data (`feor` on list jobs, the KSH file, `ksh.py`)

**Files:**
- Modify: `src/job_finder/data/jobs.toml` (`feor = "NNNN"` on mapped jobs),
  `src/job_finder/jobs.py` (`JobEntry.feor: str | None = None`, read in `load_jobs`)
- Create: `src/job_finder/data/ksh_earnings.toml`, `src/job_finder/ksh.py`
- Test: `tests/test_ksh.py`

**Interfaces:**
- Produces: `KshFigure(code: str, name: str, monthly: int, year: int)` (frozen dataclass);
  `ksh_figure(code: str | None) -> KshFigure | None`; `JobEntry.feor`.

Data file shape:

```toml
# KSH STADAT 20.1.1.52: average monthly gross earnings of full-time employees by
# FEOR'08 occupation (employers of 5+). https://www.ksh.hu/stadat_files/mun/hu/mun0115.html
# Typed by hand; a new year: change `year` and the figures.
year = 2025
[feor]
"3143" = { name = "Számítógéphálózat- és rendszertechnikus", monthly = 921073 }
```

- [ ] **Step 1: Find the codes and figures.** Open the KSH table (public open data) and
  the FEOR'08 list; for every job in `jobs.toml`'s IT section and for these picked-job
  kinds (system administrator, IT support, helpdesk, IT technician, network, security,
  application support, project coordination if listed) note the FEOR'08 code and its
  2025 figure. List them in this plan under "Codes for the author's check". A job you
  can't map with confidence gets no code.
- [ ] **Step 2: Write the failing tests**

```python
def test_every_list_code_has_a_ksh_figure():
    for entry in load_jobs().values():
        if entry.feor is not None:
            assert ksh_figure(entry.feor) is not None, entry.id

def test_ksh_figure_reads_the_file():
    figure = ksh_figure("3143")
    assert figure is not None and figure.year == 2025 and figure.monthly > 100_000

def test_unknown_or_missing_code_gives_none():
    assert ksh_figure("0000") is None and ksh_figure(None) is None
```

- [ ] **Step 3:** `uv run pytest tests/test_ksh.py -q` → FAIL (module missing).
- [ ] **Step 4:** Write the data file, `ksh.py` (`@cache`d load like `jobs.load_jobs`),
  `JobEntry.feor`, and the codes in `jobs.toml`.
- [ ] **Step 5:** `uv run pytest tests/test_ksh.py tests/test_jobs*.py -q` → PASS.
- [ ] **Step 6:** Commit `feat(pay): FEOR codes on list jobs and the KSH 2025 figures`.

### Task 2: The ask (`apply_values.salary_ask`)

**Files:**
- Modify: `src/job_finder/apply_values.py`
- Test: `tests/test_apply_values.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `salary_ask(own, similar, ksh: int | None = None) -> SalaryAsk | None`
  (`ksh`: the full KSH monthly average); `SalaryAsk.basis` gains `"ksh"`;
  `KSH_SHARE`, `KSH_TOLERANCE`.

Rule when the ad states no pay (`own` gives no figure): `base = KSH_SHARE * ksh`;
`top` = 75th percentile of 5+ similar figures (as now). Found ads win when `top` exists
and (`ksh` is None or `top < base * (1 - KSH_TOLERANCE)` or
`top > base * (1 + KSH_TOLERANCE)`); else `base` when `ksh` is given; else None.
An ad with any stated figure: unchanged.

- [ ] **Step 1: Write the failing tests**

```python
def test_ksh_when_the_ad_says_nothing_and_few_similar_ads():
    assert salary_ask(None, [], ksh=921_073) == SalaryAsk(790_000, "ksh", 0)  # 782 912

def test_close_similar_ads_keep_the_ksh_figure():
    near = _similar(*[780_000] * 6)  # within 15 % of 782 912
    assert salary_ask(None, near, ksh=921_073).basis == "ksh"

def test_far_similar_ads_win():
    low = _similar(*[500_000] * 6)
    assert salary_ask(None, low, ksh=921_073) == SalaryAsk(500_000, "similar", 6)

def test_stated_pay_ignores_ksh():
    assert salary_ask(Pay(500_000, 600_000, "month"), [], ksh=921_073).basis == "range"
```

- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** run the file → PASS
  (the existing tests too: `ksh` defaults to None).
- [ ] **Step 5:** Commit `feat(pay): the ask uses 85 % of KSH, corrected by found ads`.

### Task 3: The kit (list job, similar ads by it, the note)

**Files:**
- Modify: `src/job_finder/db/extractions.py` (`pay_facts` rows gain the title:
  `(id, role_family, job_type, title, Pay)`), `src/job_finder/web/apply.py`
  (`list_job_for`, `similar_pay`, `worked_out`), `src/job_finder/web/app.py:733-760`,
  `src/job_finder/web/strings/en.toml`, `hu.toml`
- Test: `tests/test_apply_web.py`, the `pay_facts` test (find it with
  `grep -rn pay_facts tests`)

**Interfaces:**
- Consumes: `ksh_figure`, `JobEntry.feor` (Task 1); `salary_ask(..., ksh=)` (Task 2).
- Produces:
  - `list_job_for(picked: Sequence[str], *texts: str) -> JobEntry | None` — the first
    match among `picked` (`jobs.jobs_in`), else the first in the whole list's order.
  - `similar_pay(rows, posting_id, facts, job: JobEntry | None = None)` — with `job`:
    the rows whose title or job type `jobs.matches(job, …)`; without: as now.
  - `worked_out(..., job: JobEntry | None = None)`; string `apply.salary_from_ksh`.

- [ ] **Step 1: Write the failing tests** (web, with `_facts`/`_ad` helpers as the
  existing salary tests): an ad titled like a list job with a `feor` code, no pay, no
  similar ads → value `salary_text(round_up(0.85 × figure))`, note starts with
  `t("apply.salary_from_ksh", job=…, year=2025)`; 6 same-job ads with pay far below →
  basis similar, note names 6; an ad matching no list job → today's result; two list
  jobs matching, one of them picked by the account → the picked one is used.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement; in `app.py` pass
  `picked_jobs(conn, profile_id)` to `list_job_for(picked, row["title"], facts.job_type)`
  and `ksh_figure(job.feor).monthly` through `worked_out` to `salary_ask`.
- [ ] **Step 4:** the five checks (`CLAUDE.md`) → all clean.
- [ ] **Step 5:** `docs/plan-apply-values.md`: one line under Expected salary linking this
  plan. Commit `feat(pay): similar ads by list job, KSH when they are few`.

## Codes for the author's check

From KSH STADAT 20.1.1.52 (2025, all ages): rendszergazda, Linux engineer 2152
(937 570); IT support, helpdesk, application support 3142 (951 276); IT technician 3141
(895 645); network engineer 2153 (1 175 867); software, backend, full stack, embedded,
game developers 2142 (1 364 606); Java, Python, .NET, PHP, JavaScript, mobile developers
2144 (1 093 150); frontend, web developers 2143 (1 102 824); DBA 2151 (1 229 809);
business analyst (IT) 2141 (1 355 026); IT manager 1322 (1 991 839); telecom technician
3146 (855 180); accountant 2513 (906 836). **No code** (no FEOR row fits well): security
analyst/engineer, tester, data roles, cloud, DevOps, IT project manager, SAP, UX, IT
architect, the author's GRC, operations and service-technician picks.

The table also has an under-30 column (stored as `under_30`, not used): for
rendszergazda 711 002 (76 % of the average), IT support 798 207 (84 %).
