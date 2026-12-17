# Incident response

What to do when something at minmatar.org breaks, is attacked, or loses data. It is written for a small volunteer team: one person can run a whole incident from this page, and nobody is expected to be on call. How fast each system should come back, and how much data it may lose, is in [disaster-recovery.md](disaster-recovery.md).

Host-specific values (addresses, accounts, keys, firewall rules, who holds which credential) are deliberately not here. They are in the team's private operations notes.

## What counts as an incident

Anything that stops pilots using the alliance's services, puts data at risk, or might mean someone has access they shouldn't. When unsure, call it an incident: closing one that turned out to be nothing costs a few minutes.

| Severity | Examples | Response |
| --- | --- | --- |
| **SEV1** | The site or API is down for everyone; data loss or corruption; a suspected break-in or leaked credential; the backups have stopped | Start now, whatever the time. Tell the IT owner straight away |
| **SEV2** | One major feature is down (fleet voice, the Discord bot, logins, deploys); a scheduled job keeps failing; the disk is filling | Start the same day |
| **SEV3** | Something is slow or partly broken and a workaround exists | Open an issue and fix it in normal work |

A SEV2 that hits a big fleet or a campaign op is treated as a SEV1 for that time.

## Roles

One person can hold every role. In a bigger incident, split them.

- **Incident lead**: owns the incident until it is closed. Decides what to try, keeps the timeline, and hands over explicitly ("you have it now") if they have to leave.
- **Communications**: keeps pilots and leadership told, so the lead can work.
- **Key holder**: anyone restoring backups needs a key holder ([backups.md](backups.md)). Agents never hold the restore credential or the private key.

An AI agent can be the first to notice and can do the investigation, but it follows [reversibility.md](reversibility.md) during an incident exactly as at any other time: a person approves anything tier 3 or 4. An outage is not a reason to skip the approval.

## The steps

### 1. Notice and open

Signals come from Sentry (application errors and cron monitors, [monitoring.md](../architecture/monitoring.md)), a deploy failure notice in Discord, the #help channel, or pilots in fleet. There is no outside uptime check or host monitoring yet ([production-host.md](production-host.md)), so an outage can first show up as pilots complaining.

Open the incident: pick a lead, note the time it started (UTC), and start a timeline in the team's private operations log. Write in the timeline as you go, not afterwards.

### 2. Assess

Answer these first, in this order:

1. **Is anyone's data or access at risk right now?** If there's any sign of a break-in or leaked secret, go to [Suspected compromise](#suspected-compromise) before anything else.
2. **What is affected?** Website, API, Discord bot, voice, Metabase, deploys, backups.
3. **What changed?** The last deploy and merge to `main`, a scheduled job, a provider outage (Discord, ESI, Let's Encrypt, the object storage provider).
4. **Are the backups healthy?** Check the nightly backup and binary-log shipping monitors in Sentry. If either has missed a run, the restore that would rescue a mistake may not exist: be more careful, and fix the backups as part of the incident.

Set the severity, and change it as you learn more.

### 3. Contain

Stop it getting worse before fixing it. Prefer actions that are easy to undo:

- Revert the last merge with a pull request (merging redeploys, [deploys.md](../architecture/deploys.md)).
- Stop one failing Compose service or Celery queue rather than the whole stack.
- Pause a feature from the app's own settings rather than editing the database.
- Revoke a key rather than delete an account.

Before any production write that only a restore could undo, follow "Making a tier 3 change safer" in [reversibility.md](reversibility.md): dry run, check backups, export the rows, write down the time.

### 4. Communicate

- **Pilots** need to know what is broken, whether they need to do anything, and when to expect the next update. Post it in the usual announcement channel. Never post host details, the cause of a security incident before it's fixed, or pilot data.
- **Leadership** gets the same, plus anything that needs a decision.
- For a SEV1, post an update at least every couple of hours until it is resolved, even if the update is "still working on it".

### 5. Recover

Fix the cause and bring the service back. For data loss use [restore-runbook.md](restore-runbook.md): never restore over production directly. For losing the host use "Rebuilding the host" in [production-host.md](production-host.md) and the order in [disaster-recovery.md](disaster-recovery.md).

Before closing, check: the site and API answer, logins work, the Celery queues are draining (`python manage.py celery_queues status`), the next run of each Sentry cron monitor checks in, and the backup monitors are green.

### 6. Review

For every SEV1 and SEV2, write a short review within a week, in the private operations log:

- What happened, and the timeline.
- Impact: who was affected, for how long, what data was lost.
- What went well, and what slowed us down.
- Follow-ups: each one an issue or pull request with an owner. Fix this page, the runbooks or the monitors when they were wrong or missing.

Reviews are blameless: they look at what let the mistake happen, not who made it. Public follow-up issues describe the work, never the exploit (`.claude/rules/issues.md`).

## Playbooks

Short first moves for the incidents we expect. Each one ends in the steps above.

### Site or API down

1. Look at Sentry for a spike of errors, and at the last deploy.
2. If the last deploy is the cause, revert it with a pull request. `scripts/deploy.sh` rolls back a container that never gets healthy on its own, so a half-finished deploy usually leaves the previous release serving. The Celery workers restart before `app`, so they may already be on the new release.
3. On the host: are the Compose services running and healthy, is the host MariaDB up, is the disk full, is nginx up?
4. Everything up but unreachable: check DNS for minmatar.org and the TLS certificate's expiry.

### Deploy failed

The Discord failure notice says what failed and whether the site is still on the previous release ([deploys.md](../architecture/deploys.md)). If it is, this is a SEV3: fix the branch and deploy again. If it isn't, treat it as "Site or API down".

### Bad data or data loss

1. Stop whatever is writing the bad data (the task, the feature, the person or agent).
2. Write down the time, and if you can, the bad statement's time from the binary log.
3. Have a key holder restore to an isolated instance and export the affected rows ([restore-runbook.md](restore-runbook.md), "Recover a dropped table").
4. Load only those rows into production, after a second person has checked them.

Anything that left the database (Discord roles, DMs, messages, in-game actions) isn't undone by a restore: fix those separately.

### Suspected compromise

Signs: logins or SSH sessions nobody recognises, a key used from somewhere unexpected, unexplained admin changes, a secret pasted somewhere public, files changed on the host.

1. It is a SEV1. Tell the IT owner now, and keep the incident to the people who need to know.
2. **Preserve evidence before cleaning up**: note what you saw, copy the relevant logs off the host, don't reboot or wipe yet unless the attacker is actively doing damage.
3. **Cut access**: revoke the affected keys and tokens, remove unknown SSH keys and sessions, disable the affected accounts. Start with the credential most likely used.
4. **Rotate** every secret the attacker could have read: env files, Discord bot token, ESI application secret, database passwords, the backup upload credential, Sentry and other API keys. The offline restore credential and private key are not on the server, so the backups stay readable even if the host is lost ([backups.md](backups.md)).
5. If the host can't be trusted, rebuild it rather than clean it ([disaster-recovery.md](disaster-recovery.md)).
6. Find out what data was exposed. If pilots' data was, leadership decides what to tell them.

### Backups stopped

A missed or failed backup or binary-log monitor is a SEV1 even when everything else works: until it's fixed, a mistake can't be undone. Find out why (disk, credential, provider, a changed script), run the job by hand, and confirm the monitor checks in. If backups were down for a while, write down the gap: data from that window can't be restored point in time.

### Disk filling

The disk check monitor alerts on the backup working area. Free space with the Docker prune and by clearing old build cache first; never delete binary logs that haven't been shipped. Find what grew before deleting anything else.

### Fleet voice down

Follow the `mumble-voice` skill (`.claude/skills/mumble-voice/SKILL.md`) and [mumble-architecture.md](../mumble-architecture.md). `python manage.py voice_status` shows the service's state. During a fleet, tell FCs to fall back to Discord voice while it's fixed.

### Discord bot down, or a Discord or ESI outage

Check the provider's status page first: if Discord or ESI itself is down there is nothing to fix on our side but the queues that back up. Afterwards, check the Celery queues drain and that role sync catches up.

### An AI agent did something wrong

Stop the agent's session, revoke its key if it has one ([agent-discord-access.md](../auth/agent-discord-access.md)), and read its audit log to see exactly what it did. Undo by [reversibility.md](reversibility.md), then fix the instructions or rules that let it happen.
