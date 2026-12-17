# Access and secrets

Who can reach what in production, where each kind of secret lives, how secrets are rotated, and what to do when someone leaves. The values themselves (keys, passwords, tokens, addresses, who holds which key) are never in this repository: they are in the env files on the server, in GitHub's encrypted secrets, and in the team's private records.

## Rules

- **Least access.** People get the access their job needs and no more. In the website that means scoped permissions for the features they use ([authorization.md](../auth/authorization.md)); only the IT owner is a Django superuser.
- **Two-factor everywhere it counts.** Anyone with elevated access (server, GitHub admin, Django staff, Discord admin, the registrar, Sentry, the backup storage) uses two-factor authentication, not SMS.
- **Keys, not passwords, for the server.** SSH accepts keys only. Each person or machine has its own key; keys are never shared.
- **Machines get one job.** The deploy accounts' keys can only run their forced-command gate ([production-host.md](production-host.md)); nothing else.
- **Agents act through people.** AI agents work from alliance-managed devices, and a person approves anything that changes production, access, DNS or data before it happens ([reversibility.md](reversibility.md)).
- **Nothing secret in the repository.** The repository is public. `.env` files are gitignored; examples (`.env.example`, `backend/.env.example`, `bot/.env.example`, `frontend/.env.example`) hold placeholder values only.
- **Reviewed monthly.** Elevated access is reviewed on the 1st of each month, and access unused for 60 days is removed.

## Access by role

| Role | Has | How it is granted |
| --- | --- | --- |
| IT owner | Root on the server, GitHub organization owner, Django superuser, registrar and DNS, Sentry and backup storage owner, a copy of the offline backup keys | The alliance's leadership names them |
| Maintainers | Push to branches and pull requests on GitHub; Django staff with scoped permissions for the admin pages they use; Sentry member | The IT owner, on request, recorded in the access review |
| Backup key holders | The offline restore credential and private decryption key ([backups.md](backups.md)) | The IT owner names at least one besides themselves |
| Feature teams (people team, recruiters, FCs, chiefs) | Website permissions for their features only, mostly through Discord roles ([discord-groups.md](../auth/discord-groups.md)) | Their team lead, through the usual role flow |
| Leadership dashboards | Metabase accounts, read-only on production data | The IT owner |
| Website deploy account | Its forced-command gate on the server, nothing else | Its key is the `UBUNTU_SSH_KEY` GitHub secret |
| Amamake deploy account | Its own forced-command gate, nothing else | Its key is held by the Amamake hub's maintainers |
| AI agents | What the person directing them has, through that person's device and accounts; MCP access on the API by key or by a pilot's own sign-in ([agent-pilot-sign-in.md](../auth/agent-pilot-sign-in.md)) | The person they act for; agent keys are listed in Django admin |

## Where secrets live

| Secret | Where | Used by |
| --- | --- | --- |
| Backend settings: Django `SECRET_KEY`, database password, Discord bot and OAuth secrets, EVE SSO client secret, Reddit, Twitch and YouTube app secrets, Sentry DSNs, the shared secret between frontend and API | `.env` in the server's checkout (shape in `backend/.env.example`) | `app`, the Celery workers, `beat` |
| Metabase's database login, fleet voice secrets (Ice, server and superuser passwords, internal callback secret) | The same `.env` (shape in `.env.example`) | `metabase`, `voice-murmur`, `voice-auth` |
| Bot token and its API token | `bot/.env` (shape in `bot/.env.example`) | `bot` |
| Website secrets: the shared secret, Sentry, Turso, web push (VAPID) keys | `frontend/.env` (shape in `frontend/.env.example`), passed to the build as a Compose secret | `frontend` |
| Deploy: the server's address, the deploy account's name and key, the Discord webhook for deploy failures | GitHub Actions secrets `UBUNTU_HOST`, `UBUNTU_USERNAME`, `UBUNTU_SSH_KEY`, `DISCORD_WEBHOOK` | `.github/workflows/deployment.yml` |
| Backup upload credential and the encryption public key | The backup config on the server, readable only by the job's account | The host backup jobs ([backups.md](backups.md)) |
| Backup restore credential and decryption private key | Offline, with the key holders. Never on the server, in CI or here | Restores ([restore-runbook.md](restore-runbook.md)) |
| MariaDB root and service users, ProxySQL admin | The server, root only | The host |
| Root SSH keys | Each admin's own device | People |
| Account logins (GitHub, Discord developer apps, EVE developer apps, registrar, Sentry, backup storage, Metabase admin) | The team's shared password vault, with two-factor | People |

The env files are backed up, encrypted, with the nightly backup, so a rebuilt host gets them back from a restore ([disaster-recovery.md](disaster-recovery.md)).

## Rotation

| What | When | How |
| --- | --- | --- |
| Any secret | At once, if it may have leaked (a commit, a screenshot, a paste, a lost device) | Treat it as a SEV1 ([incident-response.md](incident-response.md)): revoke or replace it at its source, update where it is stored, redeploy, then look for misuse |
| Secrets a leaver could have seen | When someone with that access leaves | The offboarding checklist below |
| The deploy key | Yearly, and after any change of who administers GitHub | New key pair; the public half into the deploy account's restricted line on the server, the private half into `UBUNTU_SSH_KEY`; run a deploy; remove the old line |
| Backup credentials and keys | Periodically, and when a key holder changes | [backups.md](backups.md) |
| Discord bot token, EVE SSO and OAuth app secrets | When someone with developer-app access leaves, or on suspicion | Regenerate in the provider's developer portal, update the env file, redeploy |
| Django `SECRET_KEY` | Only on suspicion | Changing it signs every pilot out |

After rotating, record what changed and when in the private operations log.

## Offboarding

When someone with elevated access leaves, within seven days, and the same day if they leave on bad terms:

1. Remove their GitHub organization role and any repository access.
2. Remove their SSH key from every account on the server.
3. Remove their Django staff flag and scoped permissions; check they are not a superuser.
4. Remove their Metabase, Sentry and backup-storage accounts.
5. Remove their Discord admin roles and any developer-app access.
6. If they were a backup key holder, name a new one and rotate the backup credentials and keys.
7. Rotate every secret they could read: env files if they had server access, vault entries they could open, and the deploy key if they administered GitHub.
8. Record what was removed, by whom and when, in the access review.

## Related

- The monthly access review and its records are kept in the team's private notes.
- [reversibility.md](reversibility.md): which production actions need a person's approval.
- [production-host.md](production-host.md): the deploy gates and the host's accounts.
