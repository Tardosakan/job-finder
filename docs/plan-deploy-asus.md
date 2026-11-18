# Deployment to the Asus: Plan and Runbook

> **Where we are (2026-10-19)**
> - **Part A: done.** `job-finder backup` and the 06:30 backup timer are on `main` (`1a90437`, pushed): tested, units pass `systemd-analyze verify`, and a real backup of the dev database matched it exactly.
> - **Part B: done (B0–B9).** The Asus runs job-finder unattended. The first manual run was Run #8 (ok); the first automatic runs (06:30 backup, 07:00 collect) were both ok.
>   - B0 found that `/home/tardos` is encrypted with eCryptfs (see "Why not ~" below), so everything lives under `/srv`, uv is in `/usr/local/bin`, and hardened **system** units replace the user units and linger.
>   - git was already installed (B1 skipped). Repo access uses a read-only deploy key (B2).
>   - uv first picked Mint's system Python (`/usr/bin/python3.12`). A Mint upgrade could remove it and silently break the venv, so the venv was rebuilt with uv's own Python 3.12.15 (in `/srv/uv/python`), and `UV_PYTHON_PREFERENCE=only-managed` is now set in both units and in `/etc/environment` (B3/B4).
>   - The Asus has its own Anthropic API key (`job-finder-asus`). `.env` also sets `DISCORD_WEBHOOK_URL`, which was never set on the dev PC, so no alert ever went out before.
>   - The units are root-owned copies in `/etc/systemd/system` (not symlinks into the repo), so `tardos` can't change `User=`. After a unit change: rerun the `sudo cp` in "Updating later".
>   - **Cut-over done:** run `collect`/`enrich` only on the Asus. The dev PC's database is a frozen copy.
> - **Phone app (phase 7): done (2026-10-19), see "B11. Phone app" below.** `job-finder-web.service` runs on `127.0.0.1:8765`, published on the tailnet by `tailscale serve` at `https://asus.<tailnet>.ts.net` and installed on the phone as a PWA. The database moved to `/srv/job-finder/data/job-finder.db` (schema 4). Offline screen, alert and reboot test passed. The first real morning (`docs/plan-phase-7.md` D8) was done on 2026-10-20: swipes counted on the Asus. Phase 7 is complete.
> - **Still open, not part of this plan:** the deferred minor findings from the phase 5–6 review (e.g. a crashed standalone `enrich` stays "running"; `enrich --limit 0` means 150); reading the visible ad body instead of the glued JSON-LD text (deferred by the user).
> - **Later:**
>   - (a) Create backup files with mode 600 (they hold the same data as the database).
>   - ~~(b) Move SSH `authorized_keys` out of the encrypted home (`AuthorizedKeysFile` in `/etc/ssh/sshd_config`), so SSH logins work after a reboot; then a reboot test without logging in at the laptop.~~ **Done 2026-10-19:** keys in `/etc/ssh/authorized_keys/<user>`; after a reboot, SSH login worked while the home folder was still locked.
>   - ~~(c) An `OnFailure=` unit that sends a Discord alert when either service fails, which also covers failures before Python starts (e.g. uv can't run).~~ **Done:** `job-finder-alert@.service` (plain curl); install and test in B10.
>   - (d) Extra low-risk hardening (`ProtectKernelTunables`/`Modules`/`Logs`, `ProtectControlGroups`, `RestrictSUIDSGID`, `LockPersonality`, `RestrictRealtime`, etc.), tested on the dev PC first and then with one manual run of each service on the Asus.

**Goal:** job-finder runs unattended on the Asus (Linux Mint, also runs Pi-hole) as the normal user `tardos`. A daily collect runs at 07:00, a daily database backup runs before it (since 2026-11-18: backup 00:30, `collect --night` 01:00; the times below are the original ones), and the Asus becomes the only copy that collects.

**Two parts:**
- **Part A (dev PC, Claude builds, tested):** a `job-finder backup` command and its own systemd timer. Copying a live SQLite file in WAL mode can give a broken copy, so the backup uses SQLite's online backup API, as the manual backups so far did.
- **Part B (Asus, the user runs each step and pastes the output):** a runbook with what each command does and what output to expect.

**Spec:** `docs/design.md` §3 (runs as the normal user, not root; secrets in `.env`), §11 (old-laptop reliability: systemd timer with `Persistent=true`, DB backups), §9 phase 4.

## Why not ~

B0 showed that `/home/tardos` is encrypted with **eCryptfs**: it is only unlocked after a password login at the laptop. After a reboot, everything under `~` (the repo, `.env`, the database, `~/.config/systemd/user`, `~/.local/bin/uv`, uv's cache and its Python) is unreadable until someone logs in. User timers with linger would start, find nothing and fail, and with the webhook URL in an unreadable `.env` not even the Discord alert would go out.

So nothing the timers need lives under `/home`:

| What | Where |
|---|---|
| Repo, `.env`, `my-preferences.toml`, `logs/` | `/srv/job-finder` (owned `tardos:tardos`, mode 750) |
| `job-finder.db` and its `-wal`/`-shm` (since phase 7) | `/srv/job-finder/data` (owned `tardos:tardos`, mode 700): the web unit's only writable folder |
| Backups | `/srv/job-finder-backups` (owned `tardos:tardos`, mode 750) |
| uv | `/usr/local/bin/uv` (owned by root) |
| uv's cache and Python | `/srv/uv/cache`, `/srv/uv/python` (`UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`) |
| Units | `/etc/systemd/system/job-finder*.{service,timer}`, run with `User=tardos`. No linger needed. |

The units set `ProtectHome=yes`, which hides `/home` from the service entirely. If anything still reached for `~`, the run would fail every morning, not just after a reboot. So a run that works once proves the service never needs `~`.

**Accepted risk:** the database (job ads, preferences, run history) and `.env` (API key, webhook URL) are **not encrypted on disk** under `/srv`. Accepted because the laptop stays at home. Folder mode 750 and file mode 600 keep other local users out. If the laptop is ever lost, revoke the Anthropic key, the Discord webhook and the deploy key.

**The deploy key stays in `~/.ssh`.** It is only used for a manual `git pull`, which happens while logged in with `~` unlocked. The timers never use git.

### What else in the code assumes ~ or the current folder

| Place | Behaviour | How the deployment handles it |
|---|---|---|
| `config.py`: `backup_dir` default `Path.home() / "job-finder-backups"`; `cli.py` `--dir` help text | Under `ProtectHome=yes`, `~` is hidden, so a backup without a folder would fail | The backup unit passes `--dir /srv/job-finder-backups`; `.env` sets `JOB_FINDER_BACKUP_DIR` for manual runs |
| `config.py`: `db_path` `job-finder.db`, `log_dir` `logs` | Relative to the **current folder**: a manual run from another folder creates a new, empty database there (seen in the dry run on the dev PC) | The units set `WorkingDirectory=/srv/job-finder`; `.env` sets both to absolute paths, so manual runs are safe from any folder |
| `config.py`: `sources_path` `sources.toml` (phase 8a step 1) | Relative to the **current folder**, like the DB: a manual `collect` from another folder finds no `sources.toml` and collects nothing | The units set `WorkingDirectory=/srv/job-finder`; `.env` sets `JOB_FINDER_SOURCES=/srv/job-finder/sources.toml` (absolute) for manual runs |
| `config.py`: `load_dotenv()` | Finds `.env` by walking up from the installed package (`src/job_finder/`), not from the current folder | Works as is: `/srv/job-finder/.env` is found from anywhere |
| uv: cache (`~/.cache/uv`), managed Python (`~/.local/share/uv/python`), installer target (`~/.local/bin`) | All under `~` by default. `.venv/bin/python` links to the managed Python, so a Python under `~` breaks the venv while `~` is locked | `UV_CACHE_DIR` and `UV_PYTHON_INSTALL_DIR` in the units and in `/etc/environment`; uv installed to `/usr/local/bin` |
| `README.md` "Daily schedule" section | Describes user units under `~/.config/systemd/user` | Rewritten for system units |

Nothing else reads `~`, `$HOME` or `XDG_*` (checked with grep over `src/`). The dry run on the dev PC used a fresh clone with an unreadable `HOME` and uv's cache and Python outside it: `uv sync --frozen`, the 336 tests, `init` and `backup --dir` all worked.

## Decisions

| Topic | Decision |
|---|---|
| Location | `/srv/job-finder` (the path the unit files use), outside the encrypted home |
| Database | `/srv/job-finder/data/job-finder.db` (git-ignored), absolute path in `.env`. Until phase 7 it was `/srv/job-finder/job-finder.db`; it moved into its own folder so the web unit can write the DB and nothing else |
| Logs | `/srv/job-finder/logs/job-finder.log` (rotated at 1 MB, 5 kept) plus the systemd journal: `journalctl -u job-finder` |
| Backups | `/srv/job-finder-backups/job-finder-YYYY-MM-DD.db`, 14 days kept, outside the repo so a `git clean` can never touch them |
| Backup time | 06:30 (00:30 since 2026-11-18), before the collect (07:00, now 01:00): each backup holds the state from before that morning's run |
| Units | System units in `/etc/systemd/system` with `User=tardos`, hardened: `NoNewPrivileges`, `ProtectHome`, `ProtectSystem=strict` with `ReadWritePaths` for the project, backup and uv folders, `PrivateTmp`. The web unit (phase 7) is stricter: it writes only to `/srv/job-finder/data` and has no outbound network (`IPAddressDeny=any`, `IPAddressAllow=localhost`). |
| Phone access | Tailscale on the Asus (`--accept-dns=false`, so Pi-hole keeps its resolver) and the phone. `tailscale serve` publishes the loopback app with HTTPS on the tailnet only. Never a router port, never `tailscale funnel`. |
| Secrets | `.env` typed on the Asus (`chmod 600`), never copied over the network. Not encrypted on disk (accepted risk, see above). |
| Repo access | A **read-only deploy key** in `~/.ssh`: an SSH key that only works for this one repo and cannot push. Used only for manual `git pull` while logged in. The Asus never holds a token for the whole GitHub account. No `gh` needed. |
| Cut-over | Once the Asus has the database, the dev PC stops running `collect`/`enrich`, so the two databases never diverge and nothing is paid twice |

---

## Part A: backup command (dev PC)

**Files:** `src/job_finder/backup.py` (new), `src/job_finder/cli.py`, `src/job_finder/config.py`, `deploy/systemd/job-finder-backup.service` and `.timer` (new), `README.md`. Tests: `tests/test_backup.py`, `tests/test_cli.py`, `tests/test_config.py`.

**Interfaces:**
```python
# config.py: Settings gains
backup_dir: Path        # JOB_FINDER_BACKUP_DIR, default Path.home() / "job-finder-backups"
backup_keep: int        # JOB_FINDER_BACKUP_KEEP, default 14
# backup.py
@dataclass(frozen=True)
class BackupResult:
    path: Path
    removed: list[Path]           # old backups deleted by rotation
def backup_database(conn: sqlite3.Connection, backup_dir: Path, *, today: date, keep: int) -> BackupResult
```
- Writes `backup_dir/job-finder-{today}.db` with `conn.backup()`, through a temporary name that is renamed at the end. A second run on the same day replaces that day's file, and a crash never leaves a half-written backup under the real name.
- Checks the copy with `PRAGMA quick_check`; anything other than `ok` raises `BackupError`.
- Rotation keeps the `keep` newest files that match `job-finder-YYYY-MM-DD.db` and never touches other files in the folder.
- CLI `job-finder backup [--dir PATH] [--keep N]` prints `Backup: <path> (<size>); removed <n> old`. On failure it exits 1 and, when `DISCORD_WEBHOOK_URL` is set, sends a Discord alert, because a failed backup must not be silent (design anti-goal).
- Units: `job-finder-backup.service` (oneshot, `Nice=10`) and `job-finder-backup.timer` (`OnCalendar=*-*-* 06:30:00`, `Persistent=true`; 00:30 since 2026-11-18). Part A built them as user units; after B0 they became system units (see "Why not ~").

**Tests:**
- `test_backup_creates_dated_copy_with_the_data`
- `test_same_day_backup_replaces_file`
- `test_rotation_keeps_newest_n_and_ignores_other_files`
- `test_backup_of_wal_database_is_complete` (rows written but not checkpointed are in the copy)
- `test_backup_dir_created`
- CLI: `test_backup_command_prints_path`, `test_backup_failure_exits_1_and_alerts`
- config: `test_backup_defaults`

Each task ends with pytest, ruff and pyright clean. Then merge to `main` and push, so the Asus clones a repo that has it.

---

## Part B: runbook on the Asus

Run each step, paste the output, and wait for the go-ahead before the next one. `$` lines are commands. "Expect" says what a good result looks like. `sudo` appears only where something outside `/srv/job-finder` or the system configuration changes.

### B0. Pre-flight (done)
```bash
$ uname -m && lsb_release -ds        # CPU architecture and Mint version
$ timedatectl | grep "Time zone"     # the timers use this zone
$ df -h ~ | tail -1                  # free space
$ systemctl --user is-system-running # does systemd work?
$ for u in https://www.profession.hu https://api.anthropic.com https://github.com https://astral.sh; do \
    printf '%s ' "$u"; curl -sS -o /dev/null -w '%{http_code}\n' "$u"; done
```
Finding: `/home/tardos` is eCryptfs-encrypted, so the deployment moved out of `~` (see "Why not ~").

### B1. git (already installed on the Asus: skip)
Nothing to install. A quick check, no `sudo`:
```bash
$ git --version && ssh -V
```

### B2. Folders under /srv, a read-only deploy key, then clone the private repo
**Folders** (`sudo` only to create them under `/srv`; afterwards they belong to you):
```bash
$ sudo install -d -o tardos -g tardos -m 750 /srv/job-finder /srv/job-finder-backups
$ sudo install -d -o tardos -g tardos -m 755 /srv/uv /srv/uv/cache /srv/uv/python
$ ls -ld /srv/job-finder /srv/job-finder-backups /srv/uv
```
Expect `drwxr-x--- tardos tardos` for the first two, `drwxr-xr-x tardos tardos` for `/srv/uv`.

**Deploy key, on the Asus** (it stays in `~/.ssh`: only manual `git pull` uses it, while you're logged in):
```bash
$ ssh-keygen -t ed25519 -C "job-finder deploy key (asus)" -f ~/.ssh/job_finder_deploy -N ""
$ cat ~/.ssh/job_finder_deploy.pub
```
`-f` gives the key its own file, so no other SSH key changes. `-N ""` means no passphrase, so `git pull` never asks. This is acceptable because the key can only *read* this one repo; if the Asus is ever lost, delete the key on GitHub.

**On GitHub (any browser):** the repo → Settings → Deploy keys → Add deploy key. Title `asus`, paste the whole `ssh-ed25519 …` line, leave **"Allow write access" unchecked**, then Add key.

**On the Asus**, tell SSH to use that key for GitHub under its own host alias:
```bash
$ cat >> ~/.ssh/config <<'EOF'

Host github-job-finder
    HostName github.com
    User git
    IdentityFile ~/.ssh/job_finder_deploy
    IdentitiesOnly yes
EOF
$ chmod 600 ~/.ssh/config
$ ssh -T github-job-finder
```
The first time, SSH shows GitHub's host key fingerprint and asks `yes/no`. Compare it with the list at https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints before typing `yes`. Expect: `Hi Tardosakan/job-finder! You've successfully authenticated, but GitHub does not provide shell access.` The repo name in that greeting proves the deploy key is the one being used.
```bash
$ git clone github-job-finder:Tardosakan/job-finder.git /srv/job-finder   # the folder is empty, so this works
$ cd /srv/job-finder && git log --oneline -1 && git remote -v
```
Expect the newest commit (the one with this plan's system units) and `origin github-job-finder:Tardosakan/job-finder.git`.

### B3. uv outside home
Install the same uv version as the dev PC into `/usr/local/bin`. `UV_NO_MODIFY_PATH=1` stops the installer from editing root's shell files:
```bash
$ curl -LsSf https://astral.sh/uv/0.13.1/install.sh | sudo env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
$ command -v uv && uv --version
```
Expect `/usr/local/bin/uv` and `uv 0.13.1`. That is the path the units use.

Make your own shells use the `/srv/uv` folders too. Otherwise a manual `uv sync` would put Python under `~` and the units couldn't run it:
```bash
$ printf 'UV_CACHE_DIR=/srv/uv/cache\nUV_PYTHON_INSTALL_DIR=/srv/uv/python\nUV_PYTHON_PREFERENCE=only-managed\n' | sudo tee -a /etc/environment
$ export UV_CACHE_DIR=/srv/uv/cache UV_PYTHON_INSTALL_DIR=/srv/uv/python UV_PYTHON_PREFERENCE=only-managed   # this shell; new logins read /etc/environment
```
`/etc/environment` is read at every login (desktop, terminal, SSH) and lives outside `~`. Check after your next login with `echo $UV_CACHE_DIR`.

`UV_PYTHON_PREFERENCE=only-managed` makes uv use only its own Python under `/srv/uv/python`. Without it, uv took Mint's `/usr/bin/python3.12` on the Asus; a Mint upgrade could remove that Python and the venv would break without warning. The units set the same variable.

### B4. Install and self-test (makes no `job-finder.db`)
```bash
$ cd /srv/job-finder
$ uv sync --frozen                   # .venv exactly from uv.lock; downloads Python 3.12 into /srv/uv/python
$ readlink -f .venv/bin/python       # must start with /srv/uv/python, never /usr/bin
$ uv run pytest -q | tail -1         # the test suite on the Asus itself
```
Expect a Python path under `/srv/uv/python` (on the Asus: Python 3.12.15) and `… passed`, the same count as on the dev PC (336). If it points to `/usr/bin`, `UV_PYTHON_PREFERENCE` wasn't set: `rm -rf .venv`, set it (B3) and sync again. **Don't run any `job-finder` command yet**: the first one would create an empty database before the real one arrives in B6.

### B5. `.env` (typed on the Asus)
```bash
$ nano /srv/job-finder/.env
```
```
ANTHROPIC_API_KEY=sk-ant-...
# recommended now that it runs unattended
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
# optional: the morning AI cost message in its own channel (else the one above)
DISCORD_COST_WEBHOOK_URL=https://discord.com/api/webhooks/...
# absolute: manual runs work from any folder
JOB_FINDER_DB=/srv/job-finder/job-finder.db
JOB_FINDER_LOG_DIR=/srv/job-finder/logs
# manual `job-finder backup` goes here too
JOB_FINDER_BACKUP_DIR=/srv/job-finder-backups
```
Comments only on their own lines: the alert unit (B10) reads this file with systemd's `EnvironmentFile=`, which keeps an inline `# …` as part of the value (python-dotenv would strip it). No quotes or `export` needed.
```bash
$ chmod 600 .env && ls -l .env                     # only you can read it
$ uv run python -c "from job_finder.config import load_settings as l; s=l(); print('key set:', bool(s.anthropic_api_key), '| webhook:', bool(s.discord_webhook_url), '| db:', s.db_path, '| backups:', s.backup_dir)"
```
Run that check from `/srv/job-finder` (for `python -c`, dotenv searches from the current folder). Expect `-rw-------`, `key set: True | webhook: True | db: /srv/job-finder/job-finder.db | backups: /srv/job-finder-backups`. The key itself is never printed.

### B6. Bring over the database and your preferences
**On the dev PC (WSL)**, make a consistent snapshot. Copying `job-finder.db` directly could miss data still in the WAL file.
```bash
$ cd ~/projects/job-finder && uv run job-finder backup --dir ~/transfer --keep 100
$ scp ~/transfer/job-finder-*.db my-preferences.toml tardos@<asus-ip>:/srv/job-finder/
```
(`scp` needs SSH on the Asus: `systemctl status ssh` there. Without SSH, use a USB stick.) Copying straight into `/srv/job-finder` means the files never pass through the encrypted home.

**On the Asus:**
```bash
$ cd /srv/job-finder && test ! -e job-finder.db && echo "no db yet, good"
$ mv job-finder-*.db job-finder.db && chmod 600 job-finder.db my-preferences.toml && ls -l job-finder.db my-preferences.toml
$ uv run job-finder runs --limit 2 && uv run job-finder prefs list | wc -l && uv run job-finder ranked | tail -1
```
Expect "no db yet, good", `-rw-------` for both files, the last two runs from the dev PC, 16 lines (header + 15 preferences), and `29 shown, 71 hidden` or similar.

**Cut-over:** from now on, run `collect`/`enrich` only on the Asus. The dev PC's database is a frozen copy.

### B7. Install the system units (they run as tardos, not root)
```bash
$ cd /srv/job-finder
$ sudo cp deploy/systemd/job-finder*.service deploy/systemd/job-finder*.timer /etc/systemd/system/
$ sudo systemd-analyze verify /etc/systemd/system/job-finder*.{service,timer}   # silent when fine
$ sudo systemctl daemon-reload                                     # read the new unit files
$ sudo systemctl enable --now job-finder.timer job-finder-backup.timer
$ sudo systemctl enable --now job-finder-restore-drill.timer        # monthly, docs/restore.md
$ systemctl list-timers 'job-finder*'
$ systemd-analyze security job-finder.service | tail -1            # hardening score, lower is better
```
Expect no output from `verify`, three timers with their next runs at 00:30 (backup), 01:00–01:10 (collect) and the 1st of the month at 00:45 (restore drill), and an exposure score of about 8.3 (a plain unit with only `User=` scores 9.0; measured with systemd 259 on the dev PC). The score counts many settings this plan doesn't use. The ones it does use are the ones that matter here: no `~`, a read-only system, no privilege gain. No linger: system timers run whether or not anyone is logged in.

### B8. First runs by hand
```bash
$ sudo systemctl start job-finder-backup.service && ls -l /srv/job-finder-backups/
$ sudo systemctl start job-finder.service           # a full collect: a few minutes, waits until done
$ systemctl status job-finder.service --no-pager | head -5
$ journalctl -u job-finder -n 20 --no-pager         # needs the adm group (Mint's first user has it); else use sudo
$ tail -5 /srv/job-finder/logs/job-finder.log && uv run job-finder runs --limit 1
```
Expect one backup file, `status=0/SUCCESS`, `Run #… ok` (or `warning`) in the journal, and the new run at the top of `runs`. Both runs succeed with `ProtectHome=yes`, which proves they never touch `~`.

### B9. Next morning (after 07:10)
```bash
$ systemctl list-timers 'job-finder*' && uv run job-finder runs --limit 2 && ls /srv/job-finder-backups/
$ systemctl --failed                              # should list nothing
```
The real test of the move out of `~` is a morning after a reboot with nobody logged in: the run should be there just the same.

### B10. Failure alert (added after B9)
`job-finder-alert@.service` sends "job-finder: <unit> failed on <host>, check journalctl -u <unit>" to Discord with plain curl, so it also works when uv or the venv is what broke. Both services start it through `OnFailure=job-finder-alert@%n.service`. Tested on the dev PC as a user unit: a failing service triggered it and a local fake webhook got the message.

**Check `.env` first.** systemd's `EnvironmentFile=` keeps inline comments as part of the value. If `.env` was typed from the old B5 template, the webhook line ends in `# recommended …`, which would break the URL. Move such comments onto their own lines:
```bash
$ cd /srv/job-finder && grep -nE '=[^#]*[[:space:]]#|^export ' .env | sed 's/=.*/=…/'   # names only, never the values
$ command -v curl                                   # /usr/bin/curl
```
Expect no output from the `grep` (or fix the lines it names with `nano .env`) and `/usr/bin/curl` (else `sudo apt install curl`).

**Install** (log in first: `git pull` uses the deploy key in `~/.ssh`):
```bash
$ cd /srv/job-finder && git pull && uv sync --frozen && uv run pytest -q | tail -1
$ sudo cp deploy/systemd/job-finder*.{service,timer} /etc/systemd/system/
$ sudo systemd-analyze verify /etc/systemd/system/job-finder*.{service,timer}   # silent when fine
$ sudo systemctl daemon-reload
$ systemctl show -p OnFailure job-finder.service job-finder-backup.service
```
Expect `OnFailure=job-finder-alert@job-finder.service.service` and `OnFailure=job-finder-alert@job-finder-backup.service.service` (the instance name is the failed unit's full name, so the double `.service` is right). The timers need no re-enable.

**Test** (sends one real message):
```bash
$ sudo systemctl start job-finder-alert@job-finder.service.service
$ systemctl status job-finder-alert@job-finder.service.service --no-pager | head -5
```
Expect "job-finder: job-finder.service failed on <asus hostname>, check journalctl -u job-finder.service" in the Discord channel, and `status=0/SUCCESS`. If it fails, `journalctl -u 'job-finder-alert@*' -n 20 --no-pager` shows curl's error (e.g. `(3) URL rejected` = bad URL in `.env`, `(22) … 404` = webhook deleted).

### B11. Phone app (phase 7, done 2026-10-19)
The full steps are D1–D8 in `docs/plan-phase-7.md`, section 6b. What they left on the Asus:
- **Code:** the Asus ran `fee805e` before the phase 7 pull. That is the rollback point for phase 7, together with the version-3 backup taken just before the pull (`/srv/job-finder-backups/job-finder-<that day>.db`). Rotation deletes it after 14 days: copy it elsewhere if you want to keep it.
- **Database:** `/srv/job-finder/data/job-finder.db`, schema 4. `.env` sets `JOB_FINDER_DB` to that path. (Until 9a it also set `ALLOWED_TAILSCALE_LOGIN`; since schema 8 the login lives on the account: `uv run job-finder account login default <login>`.)
- **Another person** (9a): they join the tailnet (Tailscale admin console, share the `asus` machine or invite them), then on the Asus in `/srv/job-finder`: `uv run job-finder account add <name> --login <their Tailscale login>` and `uv run job-finder --account <name> prefs import <their file>.toml`. The web app needs no restart.
- **Tailscale:** installed from Tailscale's apt repo, `tailscale up --accept-dns=false`. In the admin console the machine is named `asus`, key expiry is disabled, and MagicDNS and HTTPS certificates are on.
- **Web unit:** `job-finder-web.service`, enabled, on `127.0.0.1:8765`. `sudo tailscale serve --bg 8765` maps `https://asus.<tailnet>.ts.net` to it. The mapping lives in tailscaled's state and survived the reboot test.
- **Port 443:** `pihole-FTL` listens on `0.0.0.0:443`, and `tailscale serve` on 443 still works: tailscaled answers on the Tailscale address itself, so they don't clash.
- **Checks passed:** 403 without and 200 with the login header (curl on the Asus), the "Can't reach the Asus" screen with the app stopped and with Tailscale off on the phone, the Discord alert for `job-finder-web.service`, and a reboot with nobody logged in.

```bash
$ systemctl is-active tailscaled job-finder-web && tailscale serve status    # quick health check
$ journalctl -u job-finder-web -n 20 --no-pager                              # the app's log (it can't write logs/)
```

### B12. The AI worker (phase 9b)
`job-finder-worker.service`: always on, runs `job-finder worker` (reads the uploaded CV
and translates it). Outbound network only to Anthropic's published API addresses
(`160.79.104.0/23`, `2607:6bc0::/48`, checked against the docs on 2026-10-27); writes
only to `/srv/job-finder/data`. It reads `ANTHROPIC_API_KEY` from `/srv/job-finder/.env`
like the collector. First install (after the 9b migration, `docs/plan-phase-9b-master-cv.md`
Task 6):
```bash
$ sudo cp deploy/systemd/job-finder-worker.service /etc/systemd/system/ && sudo systemctl daemon-reload
$ sudo systemctl enable --now job-finder-worker
$ systemctl status job-finder-worker --no-pager | head -5      # active (running)
$ journalctl -u job-finder-worker -n 20 --no-pager             # its log
```
If Anthropic ever changes its addresses, the worker's requests fail with "The AI service
couldn't be reached": update `IPAddressAllow` in the unit.

### Restore drill (only when needed)
```bash
$ sudo systemctl stop job-finder.timer job-finder-backup.timer job-finder-web job-finder-worker
$ cd /srv/job-finder/data && mv job-finder.db job-finder.db.broken && rm -f job-finder.db-wal job-finder.db-shm
$ cp /srv/job-finder-backups/job-finder-YYYY-MM-DD.db job-finder.db && chmod 600 job-finder.db && uv run job-finder runs --limit 1
$ sudo systemctl start job-finder.timer job-finder-backup.timer job-finder-web job-finder-worker
```
A backup from before 2026-10-19 is schema 3: run `uv run job-finder init` before starting the units again, or the web unit refuses to start.

### Updating later
Log in first: `git pull` uses the deploy key in `~/.ssh`.
```bash
$ cd /srv/job-finder && git pull && uv sync --frozen && uv run pytest -q | tail -1
$ sudo cp deploy/systemd/job-finder*.{service,timer} /etc/systemd/system/ && sudo systemctl daemon-reload   # only if unit files changed
$ sudo systemctl restart job-finder-web job-finder-worker                   # both keep running the old code until restarted
```
**An update with a new migration** goes through a maintenance window like phase 7's D3, outside 06:25–07:40: stop the timers and `job-finder-web`, take a backup with the **old** code, then `git pull`, `uv sync --frozen`, `uv run job-finder init`, and start everything again. Only the CLI migrates; the web unit refuses to start on an old schema.

**Since phase 8a step 1, sources come from `/srv/job-finder/sources.toml`** (git-ignored, typed on the Asus). Without it nothing is collected and the run fails with an alert. `.env` sets `JOB_FINDER_SOURCES=/srv/job-finder/sources.toml` (absolute path, on its own line; added 2026-10-21), so a manual run from any folder reads the same file as the timer. profession.hu's adapter is marked "forbidden by ÁSZF VI.1" and runs only with `enabled = true`; that is the author's choice (`docs/roadmap.md` §4.1). The steps for the first deploy with it: `docs/plan-phase-8a-1.md`, "Deploy on the Asus".

**Phase 8a step 2 (email alerts) brings migration 5** and a new `.env` line,
`JOB_FINDER_IMAP_PASSWORD=` (the alerts account's app password, on its own line), plus a
`[sources.email]` table in `sources.toml`, added only **after** the pull (the older code
refuses an unknown adapter). The steps: `docs/plan-phase-8a-2.md`, "Deploy on the Asus"
(done 2026-10-21).

**Phase 8b (ATS job boards) brings migration 6** and the dependency `defusedxml` (in
`uv.lock`), plus `[profiles.default]` tables in `sources.toml` (the boards to follow and
the place filter), added only **after** the pull (the older code refuses the unknown
top-level key `profiles`). The steps: `docs/plan-phase-8b.md`, "Deploy on the Asus"
(done 2026-10-21; run #14 ok).

A change to `offline.html` needs a bump of `CACHE` in `sw.js`, or the phone keeps the old offline page.
Updating uv itself: rerun the B3 install line with the new version number (`uv self update` would need write access to `/usr/local/bin`).

## Review Focus

1. **Laptop sleep:** if the lid or idle settings suspend the Asus, the night run (01:00) waits until it wakes (`Persistent=true`). Pi-hole already needs it awake, but check the lid setting if runs come late.
2. **Backups are on the same disk.** That protects against a bad run or a broken file, not a dead disk. Later: copy `/srv/job-finder-backups` to another machine now and then.
3. **Pi-hole blocking an API domain** would make every morning fail with a network error. B0 checks this.
4. **A second database:** any `job-finder` command run before B6 creates an empty `job-finder.db`. B6 checks for this before moving the real one in.
5. **Data under `/srv` is not encrypted** (accepted risk, see "Why not ~").
6. **Nothing may move back under `~`.** `ProtectHome=yes` makes such a mistake fail at the next run (the unit shows as failed in `systemctl --failed`), instead of only after a reboot. Since B10, any failure of either service, also one before Python starts (e.g. uv can't run), sends a Discord alert through `OnFailure=`. Only a failure of the alert itself (e.g. Discord down, webhook deleted) stays silent: check `systemctl --failed` now and then.
7. **The phone app (phase 7).** It reaches only the tailnet (`tailscale serve`, never `funnel` or a router port) and checks `Tailscale-User-Login` on every request. A lost phone: remove it in the Tailscale admin console. If the Asus disappears from the tailnet, check its key expiry is still disabled.
