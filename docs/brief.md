# Personal Job Finder – Project Brief

Oct 17, 2026 · Lauber Tardos

## Goal and scope

A personal system that finds new entry-level tech jobs around Budapest every morning, filters out what doesn't fit, scores the rest, and sends the best ones to Discord. It runs on the old Asus laptop (Linux Mint) that already hosts Pi-hole.

- **Backend first.** Collector, database, filter, scorer and notifier come before any interface. A swipe-style phone UI is a later, optional layer that reads the same database.
- **Personal use only.** It reads job ads for one person (me) and never matches other people with employers, so it is not an employment-intermediation service.
- **Portfolio project.** Published on GitHub with a README, like the Pi-hole threat checker.
- **Target roles:** IT support / help desk / service desk, IT operations, SOC and security junior roles, field and repair technician roles with new technology. Not student jobs, not assembly-line work.

## Architecture

```
 Scheduler (cron, once each morning)
     │
     ▼
 Collector ── search pages per keyword
     │
     ▼
 Parser ───── job cards → records
     │
     ▼
 Database ─── SQLite, job id stops duplicates ┄┄┄┄▶ Swipe UI (later, reads the same DB)
     │
     ▼
 Filter ───── my rules, hidden with a reason
     │
     ▼
 Detail fetch + scorer ── requirements, fit 0–100
     │
     ▼
 Notifier ─── Discord, best score first
```

Each part does one job and hands its output to the next; the swipe UI is a separate layer added last.

## Components

| Part | Does | Input → output |
| --- | --- | --- |
| Collector | Fetches search-result pages for each saved keyword (1–2 pages each), politely: one request every few seconds, browser user-agent | keyword list → raw HTML |
| Parser | Pulls each job card out of the page: id, title, company, location, posted date, experience, language, salary, link | raw HTML → job records |
| Database | SQLite; the profession.hu job id is the primary key, so a job seen before is never added twice | job records → stored jobs |
| Detail fetcher | For new jobs only, opens the ad and saves the requirements and skill tags | job link → requirements text |
| Filter | Drops jobs that break the rules (section below) and marks them hidden with a reason | stored jobs → kept / hidden |
| Scorer | Gives each kept job a fit score from keyword matches against my skills | kept jobs → score 0–100 |
| Notifier | Sends a Discord summary of today's new jobs, best score first, with links | scored jobs → Discord message |
| Scheduler | cron runs the whole pipeline once each morning, logs to a file | time → one run |

**Job sources, in order:** profession.hu search pages first. Backup if the site blocks scripts: parse my own Profession.hu and Indeed job-alert emails over IMAP.

## Data model

One SQLite table, `jobs`:

| Column | Type | Notes |
| --- | --- | --- |
| id | TEXT, primary key | profession.hu ad number, e.g. 3012984 |
| source | TEXT | profession, email-alert, … |
| title, company, location | TEXT | from the job card |
| experience, language, salary | TEXT | as shown on the card; empty if missing |
| url | TEXT | link to the ad |
| requirements | TEXT | filled by the detail fetcher |
| score | INTEGER | 0–100 from the scorer |
| status | TEXT | new, hidden, liked, applied, rejected |
| hidden_reason | TEXT | which filter rule removed it |
| first_seen | TEXT | ISO date of the run that found it |

The later swipe UI only reads `new` jobs and writes `liked` or `hidden` back to `status`.

## Filter rules and scoring

**Hide a job when** (keep the rules in a config file so they are easy to change):

- it requires German or another language besides Hungarian and English;
- the title says senior, szenior, lead, vezető or manager, or it asks for 3+ years;
- it is a student job (diákmunka, gyakornok, iskolaszövetkezet);
- it is assembly line, warehouse, sales or accounting work;
- the location is outside Budapest and Pest county (remote is fine);
- the job id is already in the database.

**Score the rest, 0–100:**

- points for my skills found in the ad or its tags: Linux, Python, Bash, SQL, Windows, hardware, helpdesk, ticketing, network, DNS, Azure, security, SIEM;
- points for entry-level wording: pályakezdő, nem kell tapasztalat, junior;
- points if a salary is shown;
- minus points for a hard requirement I don't meet, such as a completed IT degree (főiskola) or a vocational qualification.

**Search keywords to start with:** helpdesk, it support, service desk, rendszergazda, junior üzemeltető, alkalmazásüzemeltető, szerviztechnikus, hálózatüzemeltető, soc analyst, it biztonság junior, technical support, tesztelő.

## Build plan

One step per session, each tested before moving on.

1. **Reachability test.** From the Asus, `curl` a profession.hu search page and count the `job-card` elements. HTTP 200 with cards = use the site; 403 or no cards = switch to the email-alert route.
2. **Collector + parser.** Python with `requests` and BeautifulSoup; print the parsed jobs for one keyword.
3. **Database.** Create the SQLite table; insert jobs; prove a second run adds no duplicates.
4. **Filter.** Rules in a config file; log every hidden job with its reason.
5. **Detail fetcher + scorer.** Fetch requirements for new jobs only; compute the score.
6. **Notifier.** Discord webhook summary of new jobs, best first (webhook URL kept out of git).
7. **Scheduler.** cron job each morning; log file; test that it survives a reboot.
8. **GitHub.** README with architecture, setup steps, example output and limitations.
9. **Later:** a phone-friendly swipe UI that reads and writes the same database.

## Rules and constraints

- **Be polite to the sites.** Run once a day, a few seconds between requests, only my own searches. Respect each site's terms; never mass-copy or republish ads.
- **Personal use only.** No other users, no matching people with employers.
- **Secrets stay out of git.** Webhook URLs and email passwords go in a `.env` file listed in `.gitignore`.
- **Least privilege.** Runs as my normal user, not root, like the Pi-hole checker.
- **Working style.** Explain each command and what its flags do so I learn, not just paste-ready code. One step at a time; I run it and paste back the output.
