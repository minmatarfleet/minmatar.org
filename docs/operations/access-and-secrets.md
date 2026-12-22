# Access and secrets

Who can reach what in production, where each kind of secret lives, how secrets are rotated, and what to do when someone leaves. The values themselves (keys, passwords, tokens, addresses, who holds which key) are never in this repository: they are in Doppler, in GitHub's encrypted secrets, and in the team's private records.

## Rules

- **Least access.** People get the access their job needs and no more. In the website that means scoped permissions for the features they use ([authorization.md](../auth/authorization.md)); only the IT owner is a Django superuser.
- **Two-factor everywhere it counts.** Anyone with elevated access (server, GitHub admin, Django staff, Discord admin, the registrar, Sentry, the backup storage) uses two-factor authentication, not SMS.
- **Keys, not passwords, for the server.** SSH accepts keys only. Each person or machine has its own key; keys are never shared.
- **Machines get one job.** The deploy accounts' keys can only run their forced-command gate ([production-host.md](production-host.md)); nothing else.
- **Agents act through people.** AI agents work from alliance-managed devices, and a person approves anything that changes production, access, DNS or data before it happens ([reversibility.md](reversibility.md)).
- **Doppler is the source of truth for app secrets.** People change a production secret in Doppler, never in the env files on the server: the next deploy overwrites those ([Doppler](#doppler)).
- **Nothing secret in the repository.** The repository is public. `.env` files are gitignored; examples (`.env.example`, `backend/.env.example`, `bot/.env.example`, `frontend/.env.example`) hold placeholder values only. Every pull request runs `scripts/check_secrets.py` on the lines it adds (Discord webhook URLs, private keys, signed JWTs, Discord bot tokens), next to GitHub's secret scanning and push protection; a secret that lands anyway is rotated, because it stays in the history. A harmless lookalike in a test carries `secret-scan: allow`.
- **Reviewed monthly.** Elevated access is reviewed on the 1st of each month, and access unused for 60 days is removed.

## Access by role

| Role | Has | How it is granted |
| --- | --- | --- |
| IT owner | Root on the server, GitHub organization owner, Django superuser, registrar and DNS, Sentry and backup storage owner, a copy of the offline backup keys | The alliance's leadership names them |
| Maintainers | Push to branches and pull requests on GitHub; Django staff with scoped permissions for the admin pages they use; Sentry member | The IT owner, on request, recorded in the access review |
| Backup key holders | The offline restore credential and private decryption key ([backups.md](backups.md)) | The IT owner names at least one besides themselves |
| Feature teams (people team, recruiters, FCs, chiefs) | Website permissions for their features only, mostly through Discord roles ([discord-groups.md](../auth/discord-groups.md)) | Their team lead, through the usual role flow |
| Leadership dashboards | Metabase accounts, read-only on production data | The IT owner |
| Website deploy account | Its forced-command gate on the server, nothing else | Its key is `UBUNTU_SSH_KEY` in Doppler `minmatar-ci`, synced to GitHub |
| Amamake deploy account | Its own forced-command gate, nothing else | Its key is held by the Amamake hub's maintainers |
| Doppler members | The IT owner (Owner) and one deputy (Admin). On the free plan every member can read every config, so nobody else joins until the alliance moves to a plan with roles | The IT owner |
| AI agents | What the person directing them has, through that person's device and accounts; MCP access on the API by key or by a pilot's own sign-in ([agent-pilot-sign-in.md](../auth/agent-pilot-sign-in.md)) | The person they act for; agent keys are listed in Django admin |

## Where secrets live

| Secret | Where | Used by |
| --- | --- | --- |
| Backend settings: Django `SECRET_KEY`, database password, Discord bot and OAuth secrets, EVE SSO client secret, Reddit, Twitch and YouTube app secrets, Sentry DSNs, the shared secret between frontend and API | Doppler project `minmatar-backend`, config `prd`; written to `.env` in the server's checkout on each deploy (shape in `backend/.env.example`) | `app`, the Celery workers, `beat` |
| Metabase's database settings (`MB_DB_*`) | The same Doppler config and `.env` (shape in `.env.example`). Compose passes Metabase only these keys, never the rest of `.env` | `metabase` |
| Redis's password (`REDIS_PASSWORD`) and the Redis URLs that carry it (`BROKER_URL`, `CACHE_URL`, `VOICE_REDIS_URL`, each `redis://default:<password>@redis:6379/<db>`) | The same Doppler config and `.env`. Compose starts Redis with `--requirepass` and passes `VOICE_REDIS_URL` to `voice-auth`; `redis-cli` in the `redis` container signs in through `REDISCLI_AUTH` | `redis`, `app`, `beat`, the Celery workers, `voice-auth` |
| Fleet voice secrets (Ice, server and superuser passwords, internal callback secret) | The same Doppler config and `.env` (shape in `.env.example`) | `voice-murmur`, `voice-auth` |
| Bot token and its API token | Doppler `minmatar-bot` `prd`, written to `bot/.env` (shape in `bot/.env.example`) | `bot` |
| Website secrets: the shared secret, Sentry, Turso, web push (VAPID) keys | Doppler `minmatar-frontend` `prd`, written to `frontend/.env` (shape in `frontend/.env.example`) and passed to the build as a Compose secret | `frontend` |
| The server's Doppler tokens: one read-only service token per `prd` config | `/etc/doppler/<project>.token`, root-owned, readable by the deploy account only | `scripts/deploy.sh` |
| A standing Doppler admin token, so agents on the server can change secrets | A root-only file on the server (the path is in the private access-review runbook) | AI agents working through the IT owner's device, with the IT owner's approval for production changes |
| Deploy: the server's address, the deploy account's name and key, the Discord webhook for deploy failures | Doppler `minmatar-ci` `prd` (`UBUNTU_HOST`, `UBUNTU_USERNAME`, `UBUNTU_SSH_KEY`, `DISCORD_WEBHOOK`), synced by Doppler to the repository's GitHub Actions secrets | `.github/workflows/deployment.yml` |
| Backup upload credential and the encryption public key | The backup config on the server, readable only by the job's account | The host backup jobs ([backups.md](backups.md)) |
| Backup restore credential and decryption private key | Offline, with the key holders. Never on the server, in CI or here | Restores ([restore-runbook.md](restore-runbook.md)) |
| MariaDB root and service users, ProxySQL admin | The server, root only | The host |
| Root SSH keys | Each admin's own device | People |
| Account logins (GitHub, Discord developer apps, EVE developer apps, registrar, Sentry, backup storage, Metabase admin) | The team's shared password vault, with two-factor | People |

Each Doppler project also has a `dev` config for local work; nothing in `dev` is a production value. The env files are backed up, encrypted, with the nightly backup, so a rebuilt host gets them back from a restore ([disaster-recovery.md](disaster-recovery.md)).

## Rotation

| What | When | How |
| --- | --- | --- |
| Any secret | At once, if it may have leaked (a commit, a screenshot, a paste, a lost device) | Treat it as a SEV1 ([incident-response.md](incident-response.md)): revoke or replace it at its source, update it in Doppler, redeploy, then look for misuse |
| Secrets a leaver could have seen | When someone with that access leaves | The offboarding checklist below |
| The deploy key | Yearly, and after any change of who administers GitHub | New key pair; the public half into the deploy account's restricted line on the server, the private half into `UBUNTU_SSH_KEY` in Doppler `minmatar-ci` (upload it from a JSON file: `doppler secrets set` from stdin drops the key's final newline, which OpenSSH needs); let the sync reach GitHub; run a deploy; remove the old line |
| Backup credentials and keys | Periodically, and when a key holder changes | [backups.md](backups.md) |
| Discord bot token, EVE SSO and OAuth app secrets | When someone with developer-app access leaves, or on suspicion | Regenerate in the provider's developer portal, update it in Doppler, redeploy |
| The server's Doppler tokens | When someone with root on the server leaves, or on suspicion | Create a new read-only service token for the config in Doppler, replace the file in `/etc/doppler`, revoke the old token. Replace the admin token the same way, from the IT owner's Doppler account |
| Redis's password | On suspicion | Use a long alphanumeric value (it sits in URLs, where `@ / : # %` break them). Clients sign in as `default` with the password in their URL, so first set the new password in the three URLs and `REDIS_PASSWORD` in Doppler, then run `CONFIG SET requirepass` with the new value in the `redis` container and recreate the clients; a deploy makes it permanent. Redis accepts `AUTH default <password>` while it has no password, so the URLs can carry one before Redis asks for it |
| Django `SECRET_KEY` | Only on suspicion | Changing it signs every pilot out |

After rotating, record what changed and when in the private operations log.

## Doppler

Doppler holds the production app secrets, one project per env file, each with a `dev` and a `prd` config. To change a production secret:

1. Edit it in the `prd` config in the Doppler dashboard (or `doppler secrets set`).
2. Deploy (a push to `main`, or re-run the latest deploy). `scripts/deploy.sh` runs `scripts/env_from_doppler.py` first, which writes `.env`, `bot/.env` and `frontend/.env` from Doppler with the server's read-only tokens and keeps the file it replaced as `<file>.prev`.

`ALLOWED_HOSTS` in `minmatar-backend` `prd` lists every name the API is reached by (the public name, `edge`, `app` and loopback), comma-separated: a name missing from it gets 400, so add a new one there before pointing anything at it. Releases before this list was supported read the whole value as one name: set it back to `*` before rolling back that far.

Each generated file starts with a header saying it comes from Doppler. If Doppler can't be reached, the deploy goes on with the files already on disk. Values with a double quote, `#` or a space are written in single quotes. Compose and the website build would read a value with a single quote, `$`, a backslash, a newline or leading or trailing spaces differently, so the deploy stops before building and names the secret. Fix it in Doppler and deploy again.

The deploy secrets for GitHub Actions live in `minmatar-ci` `prd`, and Doppler's GitHub sync copies them into the repository's Actions secrets, so the workflow reads them as before. Change them in Doppler, not in GitHub: the next sync overwrites GitHub.

AI agents reach Doppler through the server: the standing admin token there lets them add and change secrets, and they work by name, never printing values (`doppler run`, `doppler secrets download` into a file, `doppler secrets set` from a file). A change to a `prd` secret is a production change, so the IT owner approves it first, as with any other ([reversibility.md](reversibility.md)). The monthly access review checks the token files' modes and the workplace's members and tokens.

## Offboarding

When someone with elevated access leaves, within seven days, and the same day if they leave on bad terms:

1. Remove their GitHub organization role and any repository access.
2. Remove their SSH key from every account on the server.
3. Remove their Django staff flag and scoped permissions; check they are not a superuser.
4. Remove their Metabase, Sentry, Doppler and backup-storage accounts.
5. Remove their Discord admin roles and any developer-app access.
6. If they were a backup key holder, name a new one and rotate the backup credentials and keys.
7. Rotate every secret they could read: everything in Doppler if they were a member, env files and the server's Doppler tokens if they had server access, vault entries they could open, and the deploy key if they administered GitHub.
8. Record what was removed, by whom and when, in the access review.

## Related

- The monthly access review and its records are kept in the team's private notes.
- [reversibility.md](reversibility.md): which production actions need a person's approval.
- [production-host.md](production-host.md): the deploy gates and the host's accounts.
