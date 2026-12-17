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
| Website and API database (MariaDB) | 15 minutes (agreed) | 2 hours (agreed) | 12 hours (agreed) | Meets the RPO: binary logs ship every 15 minutes. Neither RTO has been measured; the host-loss one isn't met yet (see the gaps) |
| Metabase (its own database in MariaDB) | 15 minutes (proposed) | 1 day (proposed) | 2 days (proposed) | Covered by the MariaDB backup |
| Service configuration and env files | 24 hours (agreed) | 2 hours (agreed) | 12 hours (agreed) | Archived with the nightly backup |
| Website, API, workers, bot (code) | None: rebuilt from this repository | 1 hour (revert and redeploy) | 12 hours (agreed) | Met: every deploy rebuilds from `main` |
| Fleet voice (Mumble server data) | 24 hours (proposed) | 1 day (proposed) | 1 day (proposed) | **Not met**: the Murmur volume is not in the offsite backup |
| Amamake hub | 24 hours (proposed) | 2 days (proposed) | 1 week (proposed) | **Not confirmed**: what it stores and whether it is backed up needs checking |
| Redis (cache and Celery queue) | Not backed up, by design | Rebuilt on start | Rebuilt on start | Queued tasks are lost with it; scheduled tasks re-run |
| Host setup (firewall, SSH, deploy gate, nginx sites, scheduled jobs) | Kept in the private notes | 2 hours (agreed) | 12 hours (agreed) | Documented in [production-host.md](production-host.md) and the private notes, never rehearsed |
| TLS certificates | None: reissued | 1 hour | Part of the rebuild | Let's Encrypt reissues |

Why these numbers:

- **15 minutes for the database** is what binary-log shipping already gives, so it costs nothing new. When the host survives, its local binary logs close even that gap.
- **2 hours for bad data** means a key holder has to be reachable quickly and the restore (download, decrypt, replay, export, check, load, [restore-runbook.md](restore-runbook.md)) has to be practised until it fits well inside that.
- **12 hours for host loss** leaves no room for working out a rebuild on the day: a replacement machine has to be quick to get, the rebuild has to be scripted or rehearsed, and someone has to be alerted soon after the host goes down. The gaps below list what that needs.
- **Less critical systems get longer targets** so the team can focus on the site, logins and fleet tools first.

Retention limits every target: data older than the backup retention window can't be recovered at all ([backups.md](backups.md)).

## Recovery order after host loss

Bring systems back in this order, so the parts pilots depend on most come first:

1. Host, firewall and SSH; DNS pointed at the new host if its address changed (DNS for minmatar.org is managed by the IT owner).
2. MariaDB, restored to the latest point the backups allow ([restore-runbook.md](restore-runbook.md)).
3. nginx and certificates; the env files.
4. The Compose stack through a first `scripts/deploy.sh`: website, API, Celery, the bot.
5. The deploy account and gate, then the deploy host key in `.github/workflows/deployment.yml` ([deploys.md](../architecture/deploys.md)).
6. The host's scheduled jobs, and a manual run of each to confirm the backups check in to Sentry. Until this step, nothing new is backed up.
7. Fleet voice.
8. Metabase, the Amamake hub, and the rest.

## Gaps against the targets

Open work before these targets can be met. Each should become an issue or pull request with an owner.

- **Mumble server data is not backed up offsite.** Add the Murmur volume to the nightly backup.
- **The Amamake hub's data and backup aren't documented.** Find what it stores and add it to the backup if it matters.
- **No full restore has been timed end to end**, and no host rebuild has been rehearsed. Record the restore time at each drill ([restore-drill.md](restore-drill.md)) and compare it with the RTO. Rehearse a rebuild on a scratch machine at least once a year.
- **Nothing outside watches the host.** An outage can go unnoticed until pilots report it, which eats into every RTO. Add an outside uptime check and basic host alerts (disk, memory, load).
- **One host, one region.** Host loss means a full rebuild, so the 12-hour target rests on the rebuild being fast.

### What the 12-hour host-loss target needs

None of these is in place yet. Until they are, a host loss would most likely take longer than 12 hours.

- **A replacement machine within a couple of hours**: a provider account ready to order from, a chosen machine size, and the cost agreed in advance, or a cold standby.
- **A scripted host setup**: the rebuild steps in [production-host.md](production-host.md) (packages, firewall, SSH, deploy account and gate, nginx sites, scheduled jobs) as a script or configuration kept with the private notes, not done by hand from memory.
- **Alerts that reach a person**: an outside uptime check that notifies the IT owner and a backup person, so the clock doesn't start hours late.
- **A timed full restore well under the target**: the restore drill records how long a full restore takes; it needs to fit in a few hours with room to spare.
- **A rehearsed rebuild**: at least one full rebuild on a scratch machine, timed, and repeated yearly.
- **Fast DNS and deploy changes**: a low TTL on the minmatar.org records so a new address spreads quickly, and the steps to update the deploy host key ready.
- **Two key holders reachable**, so a restore doesn't wait for one person.
- **Key holders.** Restores depend on the key holders being reachable; keep at least two, as [backups.md](backups.md) requires.

## Reviewing the targets

Check the targets against the latest drill each quarter, and whenever a system is added or removed. Change this page through a pull request; a change to an agreed target needs the IT owner's sign-off.
