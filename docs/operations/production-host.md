# Production host

Everything at minmatar.org runs on one physical Linux server. Most of it is the Docker Compose stack in `docker-compose-prod.yml`, but the database, the TLS proxy and the scheduled jobs run on the host itself and are not in this repository. This page says what runs where, so the system can be understood, and rebuilt, from the docs. The one-page map of the whole system, outside services included, is [infrastructure-overview.md](infrastructure-overview.md); routine upkeep is [maintenance.md](maintenance.md); accounts and secrets are [access-and-secrets.md](access-and-secrets.md).

Host-specific values (addresses, accounts, keys, firewall rules, bucket names) are deliberately not here. They are in the team's private operations notes. Last checked against the live host on 16 December 2026.

## What runs where

| Component | Runs as | Reached at | Defined in |
| --- | --- | --- | --- |
| nginx | Host system package | Ports 80 and 443 for every site below | Host config (`/etc/nginx/sites-enabled/`); routing summary in `proxy/reverse_proxy.conf` |
| `edge` (Traefik) | Compose service | `127.0.0.1:8020` (API), `127.0.0.1:4321` (website) | `docker-compose-prod.yml`, [deploys.md](../architecture/deploys.md) |
| `docker-proxy` | Compose service | Internal only (`docker_api` network, edge alone) | `docker-compose-prod.yml`: edge reads the Docker API through it: no writes (create, stop, exec, images, volumes), but reads, including container environments, still work; nothing else mounts the Docker socket |
| `app`, `frontend`, `rust` | Compose services, behind `edge` | `api.minmatar.org`, `my.minmatar.org`, `my.minmatar.org/rust` | `docker-compose-prod.yml` |
| Celery workers, `beat` | Compose services | Internal only | [celery-queues.md](../architecture/celery-queues.md) |
| `bot` | Compose service | Discord | [bot/README.md](../../bot/README.md) |
| `redis` | Compose service | Internal only | `docker-compose-prod.yml` |
| `voice-murmur`, `voice-auth` | Compose services | `voice.minmatar.org`, Mumble port 64738 | [mumble-architecture.md](../mumble-architecture.md) |
| `metabase` | Compose service | `metabase.minmatar.org` through nginx (`127.0.0.1:3000`) | `docker-compose-prod.yml` |
| MariaDB | Host system service, with ProxySQL in front | Host and Docker networks only, port 3306 | Host config; backups in [backups.md](backups.md) |
| Amamake hub | Separate Node app run by systemd | `amamake.minmatar.org` | Not in this repository |

Notes:

- **MariaDB is not in Compose.** The app, the workers and Metabase all connect to the host's MariaDB. Metabase keeps its own application database there too (`MB_DB_TYPE=mysql` in `.env`), reached through the `api.minmatar.org` hostname.
- **The backend and bot containers don't run as root.** `app`, the Celery workers, `beat` and `bot` run as the image's own user (`minmatar`, `bot`), who owns the code folder (`backend/Dockerfile`, `bot/Dockerfile`). Production commands (`docker compose exec app ...`) run as that user too; a one-off that really needs root adds `-u root`.
- **TLS ends at nginx.** Certificates come from Let's Encrypt and are renewed by the host's certbot timer. `voice-auth` reads the `voice.minmatar.org` certificate from `/etc/letsencrypt`: only that certificate's `live/` and `archive/` folders are mounted, read-only.
- **Only nginx and Mumble face the internet.** A host firewall allows SSH, HTTP, HTTPS and Mumble (64738 TCP and UDP) from outside and drops the rest, including Docker-published ports. Services that publish ports for nginx bind them to `127.0.0.1`.

## How a deploy reaches the host

1. A push to `main` runs `.github/workflows/deployment.yml`.
2. The runner connects over SSH, checking the pinned host key (see [deploys.md](../architecture/deploys.md)).
3. The deploy account's key is limited to one forced command on the host, `/usr/local/sbin/minmatar-deploy-gate`. The gate accepts only two commands and logs and refuses anything else:
   - `deploy`: `git pull` in the checkout, then `scripts/deploy.sh`.
   - `status`: print the last failure reason that `scripts/deploy.sh` wrote, which the workflow posts to Discord.
4. `scripts/deploy.sh` builds, migrates and rolls out as described in [deploys.md](../architecture/deploys.md).

The Amamake hub deploys the same way: its deploy account's key is limited to its own forced-command gate, which accepts only uploads into the account's incoming folder and the release command, and logs and refuses anything else. That account has no interactive shell, port forwarding or other sudo rights.

The gate scripts live only on the host. If the host is rebuilt, it has to be recreated from the private notes before deploys work again.

## Scheduled jobs on the host

These run from cron and systemd timers on the host, not from Celery beat.

| Job | When | What it does |
| --- | --- | --- |
| Local database dump | Nightly | A full dump of every MariaDB database to local disk, kept for a week |
| Offsite backup | Nightly, after the dump | The encrypted upload described in [backups.md](backups.md) |
| Binary-log shipping | Every 15 minutes | Ships closed MariaDB binary logs offsite |
| Disk check | Every 15 minutes | Reports disk usage of the backup working area |
| Docker prune | Weekly | Removes unused images and build cache, on top of the prune each deploy runs |
| Certificate renewal | certbot systemd timer | Renews Let's Encrypt certificates that are close to expiry |

The backup, binary-log and disk jobs report check-ins to Sentry's cron monitors, which alert on a missed or failed run.

## Monitoring

- **Application errors:** Sentry, from the backend, the workers, the voice service and the browser ([monitoring.md](../architecture/monitoring.md)).
- **Scheduled jobs:** Sentry cron monitors, for the host jobs above and the Celery schedules.
- **Deploys:** a failed deploy posts its reason to Discord.
- **Host resources and uptime:** there is no host agent or outside uptime check yet. Disk, memory and load are only seen by logging in.

## Rebuilding the host

The pieces a rebuild needs, in order. Values come from the private notes.

1. The operating system, Docker with the Compose plugin, nginx, certbot and MariaDB.
2. The firewall rules and SSH configuration.
3. The deploy accounts (website and Amamake hub), their restricted keys and the deploy gates.
4. The repository checkout, the env files (`.env`, `bot/.env`, `frontend/.env`), and the nginx sites.
5. The database, restored as in [restore-runbook.md](restore-runbook.md).
6. A first `scripts/deploy.sh` run, which starts the whole stack.
7. The scheduled jobs above, and a manual run of each to confirm its Sentry check-in.
