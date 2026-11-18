# Running job-finder with Docker

A way to try job-finder on any machine. The home server does **not** use this: it runs the
same code from hardened systemd units ([`plan-deploy-asus.md`](plan-deploy-asus.md)). The
containers copy the units' rules instead of loosening them:

| Rule on the server | In `compose.yaml` |
|---|---|
| The web app listens on `127.0.0.1` only; `tailscale serve` is its one way in and adds the login header | `web` shares the `tailscale` container's network (`network_mode: service:tailscale`); no port is published to the host; Tailscale runs in kernel mode (`TS_USERSPACE: "false"`), because in userspace mode it would forward a tailnet connection to port 8765 on to the loopback, past `tailscale serve` |
| `User=tardos`, `NoNewPrivileges=yes` | the image's `jobfinder` user (uid 10001), `no-new-privileges`, every Linux capability dropped |
| `ProtectSystem=strict`, `ReadWritePaths=/srv/job-finder/data` | `read_only: true`; only the `data` volume and a `/tmp` in memory are writable |
| Only the CLI migrates the database | the one-shot `init` service runs `job-finder init` before `web` and `worker` start |
| Secrets in a git-ignored `.env` | the same `.env`, read by `env_file`; `.dockerignore` keeps it (and every `*.db`) out of the image |

## What you need

- Docker with Compose v2, on Linux (the Tailscale container needs `/dev/net/tun`).
- A Tailscale account with [HTTPS certificates](https://tailscale.com/kb/1153/enabling-https)
  turned on, and an [auth key](https://tailscale.com/kb/1085/auth-keys).
- An Anthropic API key, for reading ads and making CVs (swiping works without it).

## Steps

1. Put the keys in `.env` next to `compose.yaml`:

   ```bash
   TS_AUTHKEY=tskey-auth-...
   ANTHROPIC_API_KEY=sk-ant-...
   ```

   Optional: `config/sources.toml` (which sources run; start from `sources.example.toml`)
   and `config/cv-style.toml` (from `cv-style.example.toml`).

2. Build the image and start everything:

   ```bash
   docker compose up -d --build
   ```

   `init` creates the database in the `data` volume (with a `default` account), then
   `web` and `worker` start. The tailnet gets a machine called `job-finder`.

3. Let your Tailscale login open the default account:

   ```bash
   docker compose run --rm cli account login default you@example.com
   ```

4. Open `https://job-finder.<tailnet>.ts.net` on a phone or PC in the same tailnet.

5. Collect jobs by hand (the server does this from a timer every night):

   ```bash
   docker compose run --rm cli collect
   docker compose run --rm cli enrich
   ```

Any other command works the same way: `docker compose run --rm cli <command>`
([`usage.md`](usage.md)).

## Backups

`docker compose run --rm cli backup` writes an online backup into the `data` volume
(`/data/backups`); `docker compose run --rm cli restore-drill` checks that the newest one
opens ([`restore.md`](restore.md)). Copy them out of the volume with `docker cp`.

## CI

Every push builds the image and runs `job-finder init` in it (`.github/workflows/ci.yml`,
the `docker` job), so a change that breaks the image shows up the same day. Dependabot
keeps the base images current.
