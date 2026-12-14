# Plan: my tailored CVs on my Claude subscription

Goal: send as many applications as possible without paying the API for my own CVs.
My account's tailored CVs go through Claude Code (`claude -p`) on my claude.ai
subscription; every other account stays on the API. Decided 2026-12-14.

## How it works

- `.env`: `JOB_FINDER_FREE_CV_LOGINS=<my login>` (comma-separated, compared casefolded).
  Only my own login, never a tester's: the subscription is one person's.
- The worker (`process_next`) sends a `cv_tailor` request of such an account to
  `SubscriptionTailor` (`cv/ai.py`): the same prompt, message (`tailor_message()`) and
  schema as the API, through `ask_subscription()`.
- A subscription answer is logged in `ai_calls` with `Usage(0, 0)`, so it costs $0 and
  the daily limit doesn't stop it (its expected cost is 0). The monthly cap still
  refuses when the API spend is already over it.
- **Fallback (choice A):** when Claude Code gives no answer (not installed, not logged
  in, usage limit, timeout, crash), the API writes that CV and it is logged at its real
  cost. The worker log says `subscription CV failed (...)`.
- Claude Code runs without `ANTHROPIC_API_KEY` (it would bill the API), without tools or
  settings, with no telemetry or self-update, in `JOB_FINDER_CLAUDE_CONFIG_DIR`.
- Unchanged: the phone app, the database (no migration), job reading, CV import and
  translation (still API).

## Setup on the Asus (one time)

The worker unit can't read `/home` (encrypted, `ProtectHome=yes`), so Claude Code and
its folder live under `/srv` and `/usr/local`, and it logs in with a long-lived token.

1. Install Claude Code, then copy the real binary out of the home folder:
   ```bash
   $ curl -fsSL https://claude.ai/install.sh | bash
   $ sudo install -m 755 "$(readlink -f ~/.local/bin/claude)" /usr/local/bin/claude
   $ /usr/local/bin/claude --version
   ```
   Updating it later: repeat the `sudo install` line after `claude update`.
2. Its folder, writable by the worker (the unit's `ReadWritePaths` names it):
   ```bash
   $ sudo install -d -o tardos -g tardos -m 700 /srv/job-finder/claude-code
   ```
3. A token for the subscription (prints a long-lived token; opens a login link):
   ```bash
   $ claude setup-token
   ```
4. `nano /srv/job-finder/.env`, add (each on its own line, no comments after values):
   ```
   CLAUDE_CODE_OAUTH_TOKEN=<the token>
   JOB_FINDER_FREE_CV_LOGINS=<my Tailscale login>
   JOB_FINDER_CLAUDE_BIN=/usr/local/bin/claude
   JOB_FINDER_CLAUDE_CONFIG_DIR=/srv/job-finder/claude-code
   ```
5. Deploy and restart (the unit file changed):
   ```bash
   $ cd /srv/job-finder && git pull && uv sync --frozen && uv run pytest -q | tail -1
   $ sudo cp deploy/systemd/job-finder-worker.service /etc/systemd/system/
   $ sudo systemd-analyze verify /etc/systemd/system/job-finder-worker.service
   $ sudo systemctl daemon-reload && sudo systemctl restart job-finder-worker
   $ journalctl -u job-finder-worker -n 5 --no-pager
   ```
   Expect `tailored CVs of <login> through Claude Code (/usr/local/bin/claude)`.
6. Test: like one job on the phone, wait for the CV, then
   `journalctl -u job-finder-worker -n 20 --no-pager | grep -i subscription`.
   Expect `CV written on the subscription`. `subscription CV failed (...)` means the API
   wrote it; the reason says why (token, network, limit).

## Rollback

Remove `JOB_FINDER_FREE_CV_LOGINS` from `.env` and restart the worker: everything is on
the API again. The code can stay.
