# Disaster recovery targets

How much data each system may lose (RPO, the recovery point objective) and how long it may stay down (RTO, the recovery time objective) when something goes badly wrong, and the order to bring things back. The targets for the website, API and their database were **agreed by the IT owner on 17 December 2026**. The targets for the other systems are still proposals. All of them are checked against each restore drill.

What to do during the incident itself is in [incident-response.md](incident-response.md). How the backups work is in [backups.md](backups.md).

## The scenarios

| Scenario | Example | What recovery takes |
| --- | --- | --- |
| **Bad data** | A bad migration, a wrong `UPDATE`, a dropped table | A point-in-time restore of the affected tables to an isolated instance, then an export into production |
| **Service failure** | A container, the database service or nginx won't start; a bad deploy | Fix or revert on the same host. No restore |
| **Host loss** | Hardware failure, a compromised host, the provider losing the machine | Rebuild a new host from [production-host.md](production-host.md) and restore everything from the offsite backups |

## Targets

| System | RPO | RTO, bad data or service failure | RTO, host loss | Today |
| --- | --- | --- | --- | --- |
| Website and API database (MariaDB) | 15 minutes (agreed) | 2 hours (agreed) | 48 hours (agreed) | Meets the RPO: binary logs ship every 15 minutes. Neither RTO has been measured end to end |
| Metabase (its own database in MariaDB) | 15 minutes (proposed) | 1 day (proposed) | 2 days (proposed) | Covered by the MariaDB backup |
| Service configuration and env files | 24 hours (agreed) | 2 hours (agreed) | 48 hours (agreed) | Archived with the nightly backup; the env files' values are also in Doppler |
| Website, API, workers, bot (code) | None: rebuilt from this repository | 1 hour (revert and redeploy) | 48 hours (agreed) | Met: every deploy rebuilds from `main` |
| Fleet voice (Mumble server data) | 24 hours (proposed) | 1 day (proposed) | 1 day (proposed) | Meets the RPO: the Murmur database and config are in the nightly offsite backup since December 2026. Restore not yet drilled |
| Amamake hub | 24 hours (proposed) | 2 days (proposed) | 1 week (proposed) | **Not confirmed**: what it stores and whether it is backed up needs checking |
| Redis (cache and Celery queue) | Not backed up, by design | Rebuilt on start | Rebuilt on start | Queued tasks are lost with it; scheduled tasks re-run |
| Host setup (firewall, SSH, deploy gate, nginx sites, scheduled jobs) | Kept in the private notes | 2 hours (agreed) | 48 hours (agreed) | Documented in [production-host.md](production-host.md) and the private notes, never rehearsed |
| TLS certificates | None: reissued | 1 hour | Part of the rebuild | Let's Encrypt reissues |

Why these numbers:

- **15 minutes for the database** is what binary-log shipping already gives, so it costs nothing new. When the host survives, its local binary logs close even that gap.
- **2 hours for bad data** means a key holder has to be reachable quickly and the restore (download, decrypt, replay, export, check, load, [restore-runbook.md](restore-runbook.md)) has to be practised until it fits well inside that.
- **48 hours for host loss** allows for finding a new machine, the rebuild steps in [production-host.md](production-host.md) done by hand, and a full restore, by volunteers who may not see the alert for hours. A shorter target would need a standby host or scripted provisioning, which the alliance doesn't have.
- **Less critical systems get longer targets** so the team can focus on the site, logins and fleet tools first.

Retention limits every target: data older than the backup retention window can't be recovered at all ([backups.md](backups.md)).

## Recovery order after host loss

Bring systems back in this order, so the parts pilots depend on most come first:

1. Host, firewall and SSH; DNS pointed at the new host if its address changed (DNS for minmatar.org is managed by the IT owner).
2. MariaDB, restored to the latest point the backups allow ([restore-runbook.md](restore-runbook.md)).
3. nginx and certificates; the env files (from the backup, or from Doppler once the CLI and the tokens in `/etc/doppler` are back: the next deploy writes them).
4. The Compose stack through a first `scripts/deploy.sh`: website, API, Celery, the bot.
5. The deploy account and gate, then the deploy host key in `.github/workflows/deployment.yml` ([deploys.md](../architecture/deploys.md)).
6. The host's scheduled jobs, and a manual run of each to confirm the backups check in to Sentry. Until this step, nothing new is backed up.
7. Fleet voice.
8. Metabase, the Amamake hub, and the rest.

## Gaps against the targets

Open work before these targets can be met. Each should become an issue or pull request with an owner.

- **The Amamake hub's data and backup aren't documented.** Find what it stores and add it to the backup if it matters.
- **No full restore has been timed end to end**, and no host rebuild has been rehearsed. Record the restore time at each drill ([restore-drill.md](restore-drill.md)) and compare it with the RTO. Rehearse a rebuild on a scratch machine at least once a year.
- **Nothing outside watches the host.** An outage can go unnoticed until pilots report it, which eats into every RTO. Add an outside uptime check and basic host alerts (disk, memory, load).
- **One host, one region.** Host loss means a full rebuild, so the 48-hour target rests on the rebuild steps and the private notes being complete.

### What the 48-hour host-loss target needs

- **Alerts that reach a person**: an outside uptime check that notifies the IT owner and a backup person, so the clock doesn't start a day late.
- **A timed full restore**: the restore drill records how long a full restore takes, so we know it fits.
- **A rehearsed rebuild**: at least one full rebuild on a scratch machine, timed, repeated yearly.
- **Two key holders reachable**, so a restore doesn't wait for one person.

## Reviewing the targets

Check the targets against the latest drill each quarter, and whenever a system is added or removed. Change this page through a pull request; a change to an agreed target needs the IT owner's sign-off.
