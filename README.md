# minmatar.org

Platform for Minmatar Fleet

# Technical Architecture

The [my.minmatar.org](https://my.minmatar.org/) site is built with a [JavaScript/Astro](https://astro.build/) front-end and a [Python/Django](https://www.djangoproject.com/) back-end. It runs on a single dedicated server: the app, workers, Discord bot, Redis, Metabase and Mumble voice are [Docker](https://www.docker.com/) containers in `docker-compose-prod.yml`, behind a Traefik proxy (`edge`) and the host's nginx, and the MariaDB database runs on the host itself. [docs/operations/infrastructure-overview.md](docs/operations/infrastructure-overview.md) maps the whole system and its outside services; [docs/operations/production-host.md](docs/operations/production-host.md) shows what runs where on the server.

Authentication is handled via single-sign-on with [Discord](https://discord.com/), and the site also integrates with the [Eve Swagger Interface](https://esi.evetech.net/ui/#/).

The source code is hosted on GitHub, and the CI/CD pipeline is built using GitHub Actions. Operational monitoring is implemented using [Sentry](https://minmatar-fleet.sentry.io/).

# Local development

Docker is used for **infrastructure only**. Application code runs on your machine with normal commands.

## One terminal (recommended)

From the repo root, after completing the [Quickstart](#quickstart) setup once:

```bash
./dev.sh
```

Or:

```bash
make dev
```

This starts MariaDB and Redis (`docker compose up -d`), then runs the Django API, Celery worker (all queues), Celery Beat and frontend in one terminal. The mobile app is a dormant proof of concept and is not started unless you ask for it: `./dev.sh --mobile` or `make dev MOBILE=1`. Logs are prefixed (`[api]`, `[celery]`, etc.). Press **Ctrl+C** to stop everything.

The Discord bot is not included — run it separately when you need it (see below).

## Individual services

Use these when you only need part of the stack, or when debugging a single process:

| What | Where | Command |
| --- | --- | --- |
| MariaDB + Redis | repo root | `docker compose up -d` |
| Django API | `backend/` | `pipenv run python manage.py runserver` |
| Celery worker (all queues) | `backend/` | `pipenv run celery -A app worker -l info -Q celery,feed,intel,fleets,campaigns,eveonline,notifications_esi,market,industry,media,community,voice` |
| Celery worker (one queue, e.g. the fast lane) | `backend/` | `pipenv run celery -A app worker -l info -Q celery` (queues: [docs/architecture/celery-queues.md](docs/architecture/celery-queues.md)) |
| Celery Beat | `backend/` | `pipenv run celery -A app beat -l info` |
| Discord bot | `bot/` | `pipenv run python main.py` |
| Frontend | `frontend/app/` | `npm run dev` |
| Mobile (dormant PoC) | `mobile/` | `npm run start:tunnel` (use `start:lan` if not on WSL) |

Celery workers and Beat are only needed when you are testing background jobs or scheduled tasks.

Production deployment uses `docker-compose-prod.yml` and is unchanged.

Further setup: [Discord](docs/developer_discord_setup.md), [data seeding](docs/developer_data_seeding.md), [runtime profiles](docs/runtime-profiles.md). Every other document (frontend design, auth, market pricing, the killmail feed, notifications, desktop) is listed in the [docs index](docs/README.md).

## Other apps in this repo

| App | Where | Docs |
| --- | --- | --- |
| Desktop overlay (Electron, Windows) | `desktop/` | [desktop/README.md](desktop/README.md) |
| Discord bot | `bot/` | [bot/README.md](bot/README.md) |
| Mobile (Expo proof of concept) | `mobile/` | [mobile/README.md](mobile/README.md) |
| MCP servers for agents (Discord, Reddit, ...) | `mcps/` | [mcps/README.md](mcps/README.md) |

Agent rules, skills and hooks live in `.claude/`; `.cursor/` is generated from it (`python3 scripts/sync_agent_config.py`). Run the CI checks your changes need with `python3 scripts/ci_local.py` ([docs/agent-ci-hooks.md](docs/agent-ci-hooks.md)); it is optional, as GitHub CI runs every check on the pull request.

# Prerequisites

There is no separate prerequisites doc in this repo. Use the links below for tooling; project-specific steps are linked for ESI and Discord.

## Tooling

Install these before the quickstart. Versions match CI and `backend/Pipfile` unless noted.

| Requirement | Version | Install |
| --- | --- | --- |
| Python | 3.12 | [asdf](https://asdf-vm.com/guide/getting-started.html) / [mise](https://mise.jdx.dev/getting-started.html) (see [Toolchain versions](#toolchain-versions)), [pyenv](https://github.com/pyenv/pyenv#installation), or [python.org](https://www.python.org/downloads/) |
| Node.js | 22 LTS | [asdf](https://asdf-vm.com/guide/getting-started.html) / [mise](https://mise.jdx.dev/getting-started.html) (see [Toolchain versions](#toolchain-versions)), [nvm](https://github.com/nvm-sh/nvm#installing-and-updating), or [nodejs.org](https://nodejs.org/) |
| Docker | current | [Get Docker](https://docs.docker.com/get-docker/) (includes Compose on Mac/Windows; [Linux Compose install](https://docs.docker.com/compose/install/linux/) if needed) |
| Pipenv | latest | [pipenv installation](https://pipenv.pypa.io/en/latest/installation.html) |
| pre-commit | latest | [pre-commit installation](https://pre-commit.com/#install), then from repo root: `pre-commit install` |
| MariaDB client libs | system package | Required to build `mysqlclient` — [Django MySQL notes](https://docs.djangoproject.com/en/stable/ref/databases/#mysql-notes) (e.g. `sudo apt install libmariadb-dev` on Debian/Ubuntu) |

On WSL, use [Docker Desktop WSL integration](https://docs.docker.com/desktop/features/wsl/) or run Docker inside your WSL distro.

## Toolchain versions

Python and Node versions are pinned in [`.tool-versions`](.tool-versions) at
the repo root. The file is the asdf format, and [mise](https://mise.jdx.dev/)
reads it too, so either manager works:

```bash
# asdf (one-time plugin setup)
asdf plugin add nodejs
asdf plugin add python
asdf install

# or mise
mise install
```

Using a version manager is optional, but **Node 22 is not**: newer majors
(24, 26) have no prebuilt `better-sqlite3` binary, and building it from
source fails, so `npm i` in `frontend/app` breaks. Check with `node -v`
before installing frontend dependencies.

## ESI

Create a local EVE SSO application and add credentials to `backend/.env`. Official guide: [EVE SSO documentation](https://developers.eveonline.com/docs/services/sso/).

Project settings for local dev:

1. [Create an application](https://developers.eveonline.com/) named `Local`
2. Callback URL: `http://localhost:8000/sso/callback`
3. Select all scopes (or match what the app requires)

## Discord

See [docs/developer_discord_setup.md](docs/developer_discord_setup.md) for the full guide. Short version:
- Create a discord server with this template: https://discord.new/eJBCDrW8kWgA
- Go to https://discord.com/developers/applications
- Create an application called `Minmatar - Local`
- Go to OAuth2 and add `http://localhost:8000/api/users/callback` and `http://localhost:8000/oauth2/login/redirect` to Redirects
- Go to Bot and enable it
- Go to OAuth2, select the "bot" scope, give it admin role, and copy the link it creates to invite the bot to your server

# Quickstart

From the repo root:

1. `docker compose up -d` — starts MariaDB and Redis (creates the `minmatar` database on first run)

## Frontend
1. `cp frontend/.env.example frontend/app/.env`
1. `cd frontend/app`
1. `npm i`

## Backend
1. `cp backend/.env.example backend/.env`
1. Fill out the EVE Online integration section of `.env`
   - `ESI_SSO_CLIENT_ID` is the client ID from https://developers.eveonline.com/
   - `ESI_SSO_CLIENT_SECRET` is the client secret from https://developers.eveonline.com/
1. Fill out the Discord integration section of `.env`
   - Go to your application from earlier https://discord.com/developers/applications
   - Enable Developer Mode in Discord (User Settings → Advanced)
   - `DISCORD_BOT_TOKEN` is under Bot → Reset Token
   - `DISCORD_CLIENT_ID` is under OAuth2 → Client ID
   - `DISCORD_CLIENT_SECRET` is under OAuth2 → Client Secret
   - `DISCORD_GUILD_ID` is from right-click your server icon → Copy Server ID
   - `DISCORD_PEOPLE_TEAM_CHANNEL_ID` (and other channel IDs) are from Copy Channel ID; you can point them all at the same channel for local dev
1. `cd backend/`
1. `cp app/settings.py.example app/settings.py` — `settings.py` is gitignored, so this step is required. Keep secrets in `backend/.env`, not in `settings.py`, and re-copy the example when it changes
1. `pipenv install --dev`
1. `pipenv run python manage.py migrate && pipenv run python manage.py sync_pilot_features` (the sync creates the feature rows that gate pages; `./dev.sh` runs both for you)

## Tests

Backend: `cd backend && pipenv run python manage.py test --settings=app.settings_test`. See [Running backend tests](backend/README.md#running-backend-tests) for the network guard, parallel runs and coverage. Frontend: `cd frontend/app && npm run check && npm run test`.

## Mobile (optional, dormant proof of concept)
1. `cd mobile`
1. `npm i`
1. `cp .env.example .env`

## Run everything

From the repo root:

```bash
./dev.sh
```

Or `make dev`. See [Local development](#local-development) for individual service commands.

If the database user was never created (e.g. you had an old Docker volume from before init scripts), reset infra with `docker compose down -v` and run `docker compose up -d` again.

# Troubleshooting

Symptoms seen when a quickstart step was skipped:

| Error | Cause | Fix |
| --- | --- | --- |
| `ImportError: Couldn't import Django` | Backend dependencies were never installed into the pipenv virtualenv | `cd backend && pipenv install --dev` (or `pipenv sync --dev` to install exactly what `Pipfile.lock` pins) |
| `ModuleNotFoundError: No module named 'app.settings'` | `backend/app/settings.py` is gitignored and was never created | `cp backend/app/settings.py.example backend/app/settings.py` |
| `npm i` fails building `better-sqlite3` with `node-gyp` / `make` errors | Node is newer than 22; no prebuilt binary exists | Switch to Node 22 — see [Toolchain versions](#toolchain-versions) |
| `[mobile] Port 8081 is being used by another process` | Something else holds Expo's port | Free port 8081, or ignore it — mobile is optional (only started with `--mobile`) and the rest of the stack still runs |

To see which ports the stack wants: `8000` (Django), `4321` (frontend), `8081` (Expo), `3306` (MariaDB), `6379` (Redis).

# Security

Found a security problem? Report it privately: see [SECURITY.md](SECURITY.md), which also credits the people who have reported one.
