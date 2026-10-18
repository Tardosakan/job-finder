# Deployment to the Asus: Plan and Runbook

> **Where we are (2026-10-19)**
> - **Part A: done.** `job-finder backup` and the 06:30 backup timer are on `main` (`1a90437`, pushed): tested, units pass `systemd-analyze verify`, and a real backup of the dev database matched it exactly.
> - **Repo access:** a read-only deploy key replaced `gh auth login` (the user's decision). B1/B2 below are already updated.
> - **Part B: not started.** No output from the Asus yet.
> - **Next:** the user runs **B0** (read-only pre-flight) on the Asus and pastes the output; Claude checks it before B1. Then one step at a time, B1 → B9.
> - **Until B6 (cut-over):** the dev PC's `job-finder.db` is still the live copy. After B6, run `collect`/`enrich` only on the Asus.
> - **Still open, not part of this plan:** the deferred minor findings from the phase 5–6 review (e.g. a crashed standalone `enrich` stays "running"; `enrich --limit 0` means 150); reading the visible ad body instead of the glued JSON-LD text (deferred by the user).

**Goal:** job-finder runs unattended on the Asus (Linux Mint, also runs Pi-hole) as the normal user. A daily collect runs at 07:00, a daily database backup runs before it, and the Asus becomes the only copy that collects.

**Two parts:**
- **Part A (dev PC, Claude builds, tested):** a `job-finder backup` command and its own systemd timer. Copying a live SQLite file in WAL mode can give a broken copy, so the backup uses SQLite's online backup API, as the manual backups so far did.
- **Part B (Asus, the user runs each step and pastes the output):** a runbook with what each command does and what output to expect.

**Spec:** `docs/design.md` §3 (runs as the normal user, not root; secrets in `.env`), §11 (old-laptop reliability: systemd timer with `Persistent=true`, DB backups), §9 phase 4.

## Decisions

| Topic | Decision |
|---|---|
| Location | `~/projects/job-finder` (the path the unit files expect via `%h`) |
| Database | `~/projects/job-finder/job-finder.db` (default, git-ignored) |
| Logs | `~/projects/job-finder/logs/job-finder.log` (rotated at 1 MB, 5 kept) plus the systemd journal: `journalctl --user -u job-finder` |
| Backups | `~/job-finder-backups/job-finder-YYYY-MM-DD.db`, 14 days kept, outside the repo so a `git clean` can never touch them |
| Backup time | 06:30, before the 07:00 collect: each backup holds the state from before that morning's run |
| Secrets | `.env` typed on the Asus (`chmod 600`), never copied over the network |
| Repo access | A **read-only deploy key**: an SSH key that only works for this one repo and cannot push. The Asus never holds a token for the whole GitHub account. No `gh` needed. |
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
- Units: `job-finder-backup.service` (oneshot, `ExecStart=%h/.local/bin/uv run --frozen job-finder backup`, `Nice=10`) and `job-finder-backup.timer` (`OnCalendar=*-*-* 06:30:00`, `Persistent=true`).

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

Run each step, paste the output, and wait for the go-ahead before the next one. `$` lines are commands. "Expect" says what a good result looks like.

### B0. Pre-flight (read-only, safe to run now)
```bash
$ uname -m && lsb_release -ds        # CPU architecture and Mint version
$ timedatectl | grep "Time zone"     # the 07:00 timer uses this zone
$ df -h ~ | tail -1                  # free space in your home folder
$ systemctl --user is-system-running # does your user's systemd work?
$ for u in https://www.profession.hu https://api.anthropic.com https://github.com https://astral.sh; do \
    printf '%s ' "$u"; curl -sS -o /dev/null -w '%{http_code}\n' "$u"; done
```
Expect: `x86_64` (uv and Python have builds for it; anything else, stop and tell me); Mint 21.x or 22.x; `Europe/Budapest`; a few GB free; `running` (or `degraded`, also fine); an HTTP code (200/301/302/404) for every site, not `000`. A `000` usually means Pi-hole, which this machine uses for DNS, blocks the domain, and the morning run would fail.

### B1. git
```bash
$ sudo apt update && sudo apt install -y git openssh-client   # sudo only here: system packages
$ git --version && ssh -V
```
Expect two version lines (`openssh-client` is usually installed already).

### B2. A read-only deploy key, then clone the private repo
**On the Asus**, make a key used only for this repo:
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
$ mkdir -p ~/projects && git clone github-job-finder:Tardosakan/job-finder.git ~/projects/job-finder
$ cd ~/projects/job-finder && git log --oneline -1 && git remote -v
```
Expect the newest commit, which must include Part A's backup commit, and `origin github-job-finder:Tardosakan/job-finder.git`. Later `git pull`s use the same key automatically.

### B3. uv (installs into your home folder, no sudo)
```bash
$ curl -LsSf https://astral.sh/uv/install.sh | sh
$ source ~/.local/bin/env            # put uv on PATH in this shell
$ command -v uv && uv --version
```
Expect `/home/<you>/.local/bin/uv`. That is the path `ExecStart=%h/.local/bin/uv` in the unit files uses. If it prints anything else, stop: the unit files need that path.

### B4. Install and self-test (makes no `job-finder.db`)
```bash
$ cd ~/projects/job-finder
$ uv sync --frozen                   # .venv exactly from uv.lock; downloads Python 3.12 if needed
$ uv run pytest -q | tail -1         # the test suite on the Asus itself
```
Expect `… passed`, the same count as on the dev PC. **Don't run any `job-finder` command yet**: the first one would create an empty database before the real one arrives in B6.

### B5. `.env` (typed on the Asus)
```bash
$ nano .env
```
```
ANTHROPIC_API_KEY=sk-ant-...
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...   # recommended now that it runs unattended
```
```bash
$ chmod 600 .env && ls -l .env                     # only you can read it
$ uv run python -c "from job_finder.config import load_settings as l; s=l(); print('key set:', bool(s.anthropic_api_key), '| webhook:', bool(s.discord_webhook_url), '| backups:', s.backup_dir)"
```
Expect `-rw-------`, `key set: True | webhook: True | backups: /home/<you>/job-finder-backups`. The key itself is never printed.

### B6. Bring over the database and your preferences
**On the dev PC (WSL)**, make a consistent snapshot. Copying `job-finder.db` directly could miss data still in the WAL file.
```bash
$ cd ~/projects/job-finder && uv run job-finder backup --dir ~/transfer --keep 100
$ scp ~/transfer/job-finder-*.db my-preferences.toml <you>@<asus-ip>:~/
```
(`scp` needs SSH on the Asus: `systemctl status ssh` there. Without SSH, use a USB stick.)

**On the Asus:**
```bash
$ cd ~/projects/job-finder && test ! -e job-finder.db && echo "no db yet, good"
$ mv ~/job-finder-*.db job-finder.db && mv ~/my-preferences.toml .
$ uv run job-finder runs --limit 2 && uv run job-finder prefs list | wc -l && uv run job-finder ranked | tail -1
```
Expect "no db yet, good", the last two runs from the dev PC, 16 lines (header + 15 preferences), and `29 shown, 71 hidden` or similar.

**Cut-over:** from now on, run `collect`/`enrich` only on the Asus. The dev PC's database is a frozen copy.

### B7. Install the timers (your user, not root)
```bash
$ mkdir -p ~/.config/systemd/user
$ cp deploy/systemd/job-finder*.service deploy/systemd/job-finder*.timer ~/.config/systemd/user/
$ systemctl --user daemon-reload                                   # read the new unit files
$ systemctl --user enable --now job-finder.timer job-finder-backup.timer
$ loginctl enable-linger "$USER"                                   # run timers even when you're not logged in
$ loginctl show-user "$USER" -p Linger && systemctl --user list-timers 'job-finder*'
```
Expect `Linger=yes` and two timers, with their next runs at 06:30 and 07:00–07:10. `enable-linger` may ask for your password (polkit), which is normal.

### B8. First runs by hand
```bash
$ systemctl --user start job-finder-backup.service && ls -l ~/job-finder-backups/
$ systemctl --user start job-finder.service        # a full collect: a few minutes, waits until done
$ systemctl --user status job-finder.service --no-pager | head -5
$ journalctl --user -u job-finder -n 20 --no-pager
$ tail -5 logs/job-finder.log && uv run job-finder runs --limit 1
```
Expect one backup file, `status=0/SUCCESS`, `Run #… ok` (or `warning`) in the journal, and the new run at the top of `runs`.

### B9. Next morning (after 07:10)
```bash
$ systemctl --user list-timers 'job-finder*' && uv run job-finder runs --limit 2 && ls ~/job-finder-backups/
$ systemctl --user --failed                       # should list nothing
```

### Restore drill (only when needed)
```bash
$ systemctl --user stop job-finder.timer job-finder-backup.timer
$ cd ~/projects/job-finder && mv job-finder.db job-finder.db.broken && rm -f job-finder.db-wal job-finder.db-shm
$ cp ~/job-finder-backups/job-finder-YYYY-MM-DD.db job-finder.db && uv run job-finder runs --limit 1
$ systemctl --user start job-finder.timer job-finder-backup.timer
```

### Updating later
```bash
$ cd ~/projects/job-finder && git pull && uv sync --frozen && uv run pytest -q | tail -1
$ cp deploy/systemd/job-finder*.{service,timer} ~/.config/systemd/user/ && systemctl --user daemon-reload   # only if unit files changed
```

## Review Focus

1. **Laptop sleep:** if the lid or idle settings suspend the Asus, the 07:00 run waits until it wakes (`Persistent=true`). Pi-hole already needs it awake, but check B0's `systemctl --user` output, and check the lid setting if runs come late.
2. **Backups are on the same disk.** That protects against a bad run or a broken file, not a dead disk. Later: copy `~/job-finder-backups` to another machine now and then.
3. **Pi-hole blocking an API domain** would make every morning fail with a network error. B0 checks this before anything is installed.
4. **A second database:** any `job-finder` command run in B4/B5 creates an empty `job-finder.db`. B6 checks for this before moving the real one in.
