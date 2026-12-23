# Discord bot

The alliance's Discord bot: slash commands (such as `/timer`), the help-ticket panel, the buttons on notifications, buyback and LP buyback orders, fleet invites and their feedback, tribe and mentor flows, campaign reports, and voice-channel activity tracking. It talks to the backend through its API with `MINMATAR_API_TOKEN`; it never reads the database.

It is separate from the backend's own Discord integration (`backend/discord/`), which the backend and its Celery tasks use to post messages and sync roles.

## Layout

| Path | What it is |
| --- | --- |
| `main.py` | Entry point: starts the client with `DISCORD_BOT_TOKEN` |
| `app/client.py` | The Discord client: command tree, button registration, background loops |
| `app/settings.py` | Settings from `.env` (pydantic-settings) |
| `app/<feature>/` | One folder per feature: `views.py` (buttons and modals), `api.py` or `service.py` (backend calls) |
| `app/apply_reply.py` | Answers "apply" in `DISCORD_PUBLIC_CHANNEL_ID` with the corporation quiz. Needs the Message Content intent; the bot runs without it while it is off ([go-live](../docs/applications/corporation-quiz.md#the-bots-reply-to-apply)) |
| `app/custom_ids.py` | Button `custom_id` values; the backend posts messages with these buttons, so they are a contract |
| `tests/` | Unit tests (stdlib `unittest`) |

## Running it locally

```bash
cd bot
cp .env.example .env   # set DISCORD_BOT_TOKEN, DISCORD_GUILD_ID and MINMATAR_API_TOKEN
pipenv install
pipenv run python main.py
```

Use the bot from your local Discord application and test server ([docs/developer_discord_setup.md](../docs/developer_discord_setup.md)), and point `API_URL` at your local backend (`http://localhost:8000/api`, the example's default).

## Tests and lint

```bash
cd bot
pipenv run python -m unittest discover -s tests -t .
flake8 .
```

CI runs both in the `bot-check` job of `.github/workflows/pr-check.yml`, on pull requests that change `bot/` (and on every push to `main`).

## Production

The `bot` service in `docker-compose-prod.yml` builds `bot/Dockerfile` and runs `python3 main.py` with `bot/.env`, as the image's `bot` user rather than root. Every deploy recreates it with the other non-web services, so it restarts for a few seconds ([docs/architecture/deploys.md](../docs/architecture/deploys.md)). Its logs: `docker compose -f docker-compose-prod.yml logs -f bot` on the host.
