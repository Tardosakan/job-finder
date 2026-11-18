# Security review, 2026-11-18

A pass over the whole server code base (`src/job_finder/`, `deploy/`) and the new Docker
files, done with Claude Code's `/security-review` on the branch plus a read of the code
paths below. The threat model and the rules it checks against are in `CLAUDE.md` ("Rules")
and [`plan-deploy-asus.md`](plan-deploy-asus.md).

## Who could attack, and through what

| Who | Way in | What they control |
|---|---|---|
| Anyone on the internet | nothing: the server has no public port; the web app listens on `127.0.0.1` and only `tailscale serve` reaches it | — |
| A device in my tailnet, or a tester's shared-in machine | the web app over HTTPS | their own requests, with **their** Tailscale login (`tailscale serve` sets the header) |
| A web page the phone opens | the phone's browser, which carries the login header | cross-site requests |
| An employer or a job site | the ads the collector reads | ad text, which goes into the AI and onto the phone |
| Anyone with an email address | the job-alert mailbox | an email with a faked `From` line |
| A CV file | the CV upload | a PDF the account owner picks |

## What was checked

| Area | Result | Where |
|---|---|---|
| Who is who | Every request needs a `Tailscale-User-Login` that belongs to an account, else 403; trusted only because `web` refuses a non-loopback `--host` | `web/app.py` `_checked`, `cli.py` `LOOPBACK_HOSTS` |
| One account's data | Every query takes the account's `profile_id` (e.g. `... WHERE id = ? AND profile_id = ?`); tests open another account's ids and get 404 | `db/*.py`, e.g. `tests/test_added_web.py` |
| CSRF | POSTs must be `application/json` and not `Sec-Fetch-Site: cross-site`; no CORS answers, so a cross-site JSON POST can't be sent | `web/app.py` `_checked` |
| Clickjacking, sniffing | `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: same-origin` on every answer | `web/app.py` `only_the_user` |
| XSS | Jinja2 autoescapes every template; the one `Markup` builds an icon from fixed names; the scripts never use `innerHTML`, `eval` or `new Function` | `web/templates/`, `web/static/*.js` |
| SQL injection | Every value is a `?` parameter; the f-strings only put in fixed column lists or table names from the code itself | `db/`, `backup.py`, `cli.py` |
| Writes on a GET | GETs open the database with `PRAGMA query_only = ON` | `web/app.py` `reading()` |
| Template injection in CVs | The Typst template reads the CV from `cv.json`; no CV text is parsed as Typst | `cv/render.py` |
| Uploads | CV: at most 5 MB, must start with `%PDF-`, at most 10 pages; photo: at most 1 MB. Both are only the owner's own files | `web/cv.py`, `cv/pdf.py`, `cv/photo.py` |
| SSRF | Adding a job by hand takes the ad's text (its link is only stored, never fetched); ATS links must be http(s); the collector fetches only its sources' own hosts | `sources/`, `web/app.py` `/api/added` |
| Ad text into the AI (prompt injection) | The ad reader's answer must fit a strict pydantic schema, so a hostile ad can only change its own facts (its own ranking). A tailored CV is checked in code against the master CV: no word, name or number that isn't there, no contact details in the body | `extract/ai.py`, `cv/tailor_checks.py` |
| Personal data to the AI | Tailoring sends the master CV without the contact block; only the CV import reads the whole PDF | `cv/ai.py` `tailor_cv` |
| Cost abuse | A monthly cap for the whole server and a daily limit per account; the web app only queues requests, the worker spends | `worker.py`, `docs/plan-daily-limit.md` |
| Secrets | `.env` only (git-ignored, kept out of the Docker image by `.dockerignore`); the API key field is `repr=False`, so it never lands in a log line | `config.py` |
| The units | `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`; `web` may reach only localhost, `worker` only localhost and Anthropic's addresses | `deploy/systemd/` |
| Dependencies | `pip-audit` on every push and every Monday; Dependabot for Python packages, actions and base images | `.github/` |

## Found and fixed

1. **Docker: a tailnet device could set its own login (High, fixed in this review).** The
   first `compose.yaml` ran Tailscale in userspace mode. There, tailscaled forwards a
   tailnet connection to `job-finder:8765` on to `127.0.0.1:8765`, past `tailscale serve`,
   so any device in the tailnet could send `Tailscale-User-Login: <someone else>` and act
   as that account. Fix: kernel mode (`TS_USERSPACE: "false"`, `/dev/net/tun`,
   `NET_ADMIN`), where a socket bound to `127.0.0.1` can't be reached from the tailnet.
   The home server was never affected: it runs Tailscale in kernel mode.
2. **Alert emails: a look-alike host (Low, fixed).** A link in a profession.hu alert
   email was accepted when its host merely *ended* in `profession.hu`, so a faked email
   could make the collector fetch `evilprofession.hu`. Now the host must be
   `profession.hu` or a subdomain of it, over http(s)
   (`sources/profession_alert.py` `ad_id`, with tests).

## Accepted, with the reason

- **No size limit on a JSON body before it is parsed.** A huge CV upload is refused after
  base64 decoding (413), not before. Only an account's owner can send one, from inside the
  tailnet; it can slow the server, not leak or change data.
- **The `Content-Security-Policy` sets only `frame-ancestors`.** A full `script-src`
  policy would be a second layer against XSS; the first layer (autoescaping, no HTML
  built from strings in the scripts) is in place and tested.
- **The email's `From` line picks the parser.** It can be faked, but the worst a faked
  alert can do now is add a profession.hu job to the feed, and the mailbox's address is
  given only to the job sites I signed up to.
- **No passwords or sessions.** Identity is the Tailscale login, checked by Tailscale's
  own WireGuard keys; there is nothing to steal or brute-force in the app itself.
