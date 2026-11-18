# Restoring the database (disaster recovery)

The Asus backs the database up every night at 00:30 (`job-finder-backup.timer`, 14 kept in
`/srv/job-finder-backups/`). On the 1st of each month at 00:45, `job-finder-restore-drill.timer`
restores the newest backup into a temporary copy, runs SQLite's full `integrity_check`,
opens it with the app's own `open_db()` (which migrates it to the code's schema), counts
the rows that matter and deletes the copy. A failed drill alerts through Discord
(`OnFailure`), like any failed unit.

Install the drill's units once, with the others (`docs/plan-deploy-asus.md` B7):

```bash
sudo cp deploy/systemd/job-finder-restore-drill.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now job-finder-restore-drill.timer
```

Run the drill by hand at any time (Asus, `/srv/job-finder`):

```bash
uv run job-finder restore-drill --dir /srv/job-finder-backups
```

It prints `Restore drill: OK (<file>, schema N)` and each table's rows next to the live
database's.

## A real restore

1. **Stop everything that writes, and the backups** (Asus):
   `sudo systemctl stop job-finder.timer job-finder-backup.timer job-finder-restore-drill.timer job-finder-web job-finder-worker`
   (and wait for a running `job-finder.service` to finish, or stop it too). The backup
   timer matters most: a nightly backup of a broken or empty database would pass its
   quick check and rotate a good backup out.
2. **Keep the broken database** aside, never delete it first:
   `sudo -u tardos mv /srv/job-finder/data/job-finder.db /srv/job-finder/data/job-finder.db.broken`
   (and its `-wal`/`-shm` files, if there).
3. **Pick the backup**: the newest that passes the drill (it runs without a live
   database; never `job-finder init` here):
   `sudo -u tardos uv run job-finder restore-drill --backup /srv/job-finder-backups/job-finder-YYYY-MM-DD.db`
4. **Copy it in** as the owner, readable only by them:
   `sudo -u tardos install -m 600 /srv/job-finder-backups/job-finder-YYYY-MM-DD.db /srv/job-finder/data/job-finder.db`
5. **Migrate** if the code is newer than the backup: `sudo -u tardos uv run job-finder runs`
   (any CLI command migrates; `web` refuses an old schema).
6. **Start again**: `sudo systemctl start job-finder-web job-finder-worker job-finder.timer job-finder-backup.timer job-finder-restore-drill.timer`,
   then open the app. Swipes and CV changes made after the backup's night are lost.
