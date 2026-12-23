# Deploys

Merging to `main` deploys production (`.github/workflows/deployment.yml`): the runner SSHes to the host, runs `git pull` and then `scripts/deploy.sh`. The website and API stay up during a deploy.

The runner's SSH key can run only `/usr/local/sbin/minmatar-deploy-gate` on the host, which accepts two commands: `deploy` (`git pull`, then `scripts/deploy.sh`) and `status` (the last failure reason, read back when a deploy fails). The gate exists only on the host; see [production-host.md](../operations/production-host.md).

The runner only connects when the server presents the ECDSA host key pinned in `DEPLOY_HOST_FINGERPRINT` at the top of the workflow. It is the ECDSA key, not the ED25519 one, because the action's Go SSH client negotiates ECDSA first. If the server is rebuilt or its host keys change, deploys fail until you update it: `ssh-keyscan -t ecdsa <host> | ssh-keygen -lf -` prints the new value; check it against `ssh-keygen -lf /etc/ssh/ssh_host_ecdsa_key.pub` on the server.

## How a deploy runs

`scripts/deploy.sh`:

1. Writes `.env`, `bot/.env` and `frontend/.env` from Doppler (`scripts/env_from_doppler.py`, with the read-only tokens in `/etc/doppler`; see [access-and-secrets.md](../operations/access-and-secrets.md#doppler)). If Doppler can't be reached it keeps the files on disk; if a secret can't be written safely, the deploy stops here.
2. Installs the [`docker rollout`](https://github.com/wowu/docker-rollout) CLI plugin (pinned version and checksum) if it is missing.
3. Builds every image while the old containers keep serving.
4. Runs `migrate` and `sync_pilot_features` in a one-off `app` container. The old containers keep serving. If this fails, the deploy stops before any container is replaced.
5. Loads every Celery task module in a one-off `app` container (the workers' image), the way a worker does at start. If a module fails to import, the deploy stops here, before any container is replaced, instead of leaving the workers restarting in a loop.
6. Recreates the Celery workers (every `celery` and `celery-<queue>` service) with `docker compose up`, one command per worker, all at the same time. They restart while the old `app` keeps serving. A worker finishes its running tasks first, for up to 3 minutes (`stop_grace_period`), and its queue waits meanwhile; a longer task is killed. The other workers are back within seconds: in a single command none would start until the slowest had stopped. If one fails to restart, the deploy stops before `app` rolls out. They go first because a worker that receives a task it doesn't know drops the message: if `app` were on the new release first, a task added in this release could be queued before any worker could run it (Sentry's `KeyError` in `on_task_received`, as on 2026-12-15 with `refresh_campaign_active_pilots`).
7. Replaces `app`, then `frontend`, then `rust`, with `docker rollout`:
   - A second container starts next to the old one. Once it is healthy, `edge` starts sending it requests.
   - The old container is drained (its healthcheck fails, so `edge` stops routing to it), given 20 seconds to finish in-flight requests, then stopped.
   - If the new container is not healthy within 3 minutes, it is removed and the old one keeps serving.
8. Recreates the other services (beat, bot, Redis, Metabase) with `docker compose up`, as before.
9. Prunes unused images, build cache older than a week, and then the least recently used build cache above 60 GB (`BUILD_CACHE_LIMIT`). The age limit alone isn't enough: in a busy week (2026-12-18 to 12-22) disk use on the host grew by about 170 GB. `docker system df` before and after is in the deploy log. `docker image prune` alone never removed build cache, which had grown to 310 GB by October 2026.

When a step fails, the script writes one line saying what failed and whether the site is still on the previous release to `~/.minmatar-deploy-status`. The workflow reads it back and adds it to the Discord failure notice, with a link to the run. When only the cleanup (step 9) failed, the notice says the release was deployed.

The SSH command may run for 30 minutes (`command_timeout` in the workflow). The action's default is 10, and a deploy that rebuilds the website takes 9 to 10: on 2026-12-21 one was cut off during the image cleanup, and a slower one would have been cut off halfway through replacing containers.

## The pieces in `docker-compose-prod.yml`

- **`edge`** is a Traefik proxy. It owns the host ports `8020` (API) and `4321` (website), bound to `127.0.0.1` because only the host's nginx (a system package, `/etc/nginx/sites-enabled/api.minmatar.org` and `my.minmatar.org`) proxies to them, and routes only to healthy `app` and `frontend` containers. It finds them through the `traefik.*` labels, reading the Docker API through `docker-proxy` (containers, events, version and ping, no writes), never the socket itself. `scripts/deploy.sh` starts `docker-proxy` just before `edge`; an `edge` without it routes nothing.
- **`app` and `frontend`** have no host ports, so two of each can run at once.
- **`rust`** serves Rust, the component library (Storybook), at `my.minmatar.org/rust`: the `rust` target of `frontend/Dockerfile`, running `frontend/app/rust/server.mjs`. `frontend` is the `runtime` target of that same Dockerfile; it has to be named, because the last stage is `rust` and an untargeted build is the Storybook server. `edge` sends `/rust` and `/rust/*` to the `rust` service on the website entry point (its rule is longer than `frontend`'s, so it wins); everything else stays on `frontend`, which also serves the `/images` and `/fonts` the stories load. Its healthcheck (`frontend/app/rust/healthcheck.mjs`) passes once a real component has rendered. See `frontend/app/rust/README.md`.
- **Healthchecks**: `backend/healthcheck.py` and `frontend/healthcheck.mjs`. A container is healthy once it answers an HTTP request; after that only its listening socket is checked, so a burst of slow requests can't mark the only container unhealthy. `/tmp/drain` fails the check, which is how a rollout drains the old container.
- **The `web` network** holds `frontend` and `edge`, and `app` there resolves to `edge`. If the frontend is built with `API_URL="http://app:8000"` (the `standalone.env` default), its server-side calls go through `edge` too and never reach an `app` container that is still starting. Production builds with `https://api.minmatar.org`, which goes through nginx and `edge` anyway. `frontend` is not on the default network.

### Database connections

Each gunicorn worker keeps its database connection open between requests for `DB_CONN_MAX_AGE` seconds (default 60; `database_connection_options` in `backend/app/settings_env.py`, applied to the `default` database in `backend/app/settings.py.example`). Before #3529 every API request opened a connection and set the session's isolation level first, about 4 ms a request.

- **Web:** `backend/app-start.sh` runs 8 sync workers, so `app` holds up to 8 connections, idle or not. During a rollout two `app` containers run side by side, so up to 16 until the old one stops.
- **Celery workers hold none between tasks.** Celery's Django fixup closes the connection when a task starts and when it ends unless `CELERY_DB_REUSE_MAX` is set, and we don't set it (`app.tests.test_database_connections` fails if someone does without redoing this arithmetic). The 58 worker processes in `docker-compose-prod.yml` connect per task, as before.
- **Beat holds one.** Its `DatabaseScheduler` closes only connections older than `DB_CONN_MAX_AGE` on each tick and ticks every few seconds, so its connection now stays open.
- **Peak is unchanged.** A process never had more than one connection at a time. What is new is that the web workers' and beat's connections stay open while idle: 9, or 17 during a rollout.
- Keep `DB_CONN_MAX_AGE` below MySQL's `wait_timeout`, so the server never closes a connection Django still counts on. `CONN_HEALTH_CHECKS` is on: a reused connection is pinged once per request, and one the server dropped (a database restart, a network blip) is replaced instead of failing the request.
- `DB_CONN_MAX_AGE=0` in `.env` goes back to a connection per request once the containers restart; no code change is needed.
- The `production_readonly` alias (developer machines only) is not persistent.

`edge` trusts `X-Forwarded-*` headers from private addresses (the host nginx reaches it through the Docker bridge) and appends one hop to `X-Forwarded-For`. Compose sets `EDGE_PROXY_HOPS=1` on `app`, which adds that hop to `TRUSTED_PROXY_COUNT` (`backend/app/client_ip.py`), so `.env` keeps its value.

## Rules for changes

- **Migrations must work with the code that's already running.** The old containers keep serving after the migrations have run. Add columns and tables in one release; drop or rename them in a later one, after the code that reads them is gone. A field still declared on a model counts as read: the ORM selects every field. So removing a column takes two releases after the code stops using it: first remove it from the model with a `SeparateDatabaseAndState` migration that has no database operations, then drop the column in the next release.
- **Tasks must work with the workers that are already running, and the other way round.** The new workers run while the old `app` and beat are still queuing work, so a task keeps accepting the arguments the previous release sends. Renaming or removing a task takes two releases: stop queuing it (call sites and beat entries) first, then remove it once nothing queues it. A beat entry stored in the database (`PeriodicTask`) outlives the code, so delete it too, or the removed task keeps arriving and being dropped.
- **Don't publish ports on `app` or `frontend`, or give them a `container_name`.** A rollout can't start a second container if you do. Send new traffic through `edge`.
- **Container names change with every deploy** (`app-1`, then `app-2`). `docker compose exec app ...` still finds the running one; don't hard-code the container name.
- **Use `docker compose run --rm`** for one-off commands. A stopped container left under `app` or `frontend` makes `docker rollout` skip the update, so `deploy.sh` removes stopped containers of those services (and their logs) before each rollout.
- **Changing `edge` itself** (Traefik version, entry points) recreates it, which drops connections for a second or two.
- **The host's nginx must proxy to `edge`**: `127.0.0.1:8020` and `127.0.0.1:4321`, as before. A proxy that reaches `app:8000` or `frontend:4321` over a Docker network bypasses `edge` and sees downtime again.
- **The first deploy after this change** recreates the whole stack once, because the old `app` and `frontend` still hold the host ports. It has the usual short outage.

## Testing a deploy locally

`scripts/deploy-test/override.yml` points `app` at the dev MariaDB from `docker-compose.yml` (set `DB_HOST=db` and a scratch `DB_NAME` in the root `.env`) and turns off the workers, beat, bot and Metabase. `scripts/deploy-test/probe.py` sends requests nonstop and reports every failure. From the repo root, with `.env`, `frontend/.env` (`API_URL="http://app:8000"`) and an empty `bot/.env` in place (the root `.env` needs a value for each `MB_DB_*` key, even with Metabase off, because Compose refuses an empty one):

```bash
export COMPOSE_FILE=docker-compose-prod.yml:scripts/deploy-test/override.yml COMPOSE_PROJECT_NAME=rollouttest KEEP_IMAGES=1
./scripts/deploy.sh
python3 scripts/deploy-test/probe.py 150 http://127.0.0.1:8020/api/doctrines/ http://127.0.0.1:4321/ &
./scripts/deploy.sh
```

The first `deploy.sh` brings the stack up and the second is the rollout under test. `KEEP_IMAGES=1` skips the image prune, which would otherwise delete every unused image on your machine. When this was set up (October 2026), a recreate with the old compose file failed every API request for about 24 seconds; the rollout failed none of about 12,000, and a new `app` that never got healthy was rolled back with no failed requests.
