# Maintenance

The routine upkeep of the production host and the Compose stack: what runs on its own, what a person checks and when, and how versions are pinned and upgraded. The host's layout is in [production-host.md](production-host.md).

## What runs on its own

| Job | When | Where it reports |
| --- | --- | --- |
| Security updates for the operating system (unattended-upgrades) | Daily | Nowhere: a kernel or libc update waits for a reboot, see below |
| Certificate renewal (certbot timer) | Twice a day; renews certificates close to expiry | Fails quietly: see the monthly check |
| Docker image and build-cache prune | After every deploy (`scripts/deploy.sh`), and weekly from host cron | Its log on the host |
| Nightly database dump and offsite backup | Nightly | Sentry cron monitor ([backups.md](backups.md)) |
| Binary-log shipping | Every 15 minutes | Sentry cron monitor |
| Backup-area disk check | Every 15 minutes | Sentry cron monitor |
| Log rotation for host logs (logrotate) | Daily | Nowhere. Container logs are not size-limited in `docker-compose-prod.yml`, so watch their size in the weekly disk check |

## Checklists

### Weekly (5 minutes)

- Sentry: no missed or failing cron monitors; no new error spike after the week's deploys.
- The last deploy succeeded (a failure posts to Discord, [deploys.md](../architecture/deploys.md)).
- Disk use on the host is under 70%, and the Docker build cache isn't growing week on week (`docker system df`). The weekly prune keeps a week of build cache, and each deploy also cuts it to 60 GB.

### Monthly (30 minutes)

- The restore drill ([restore-drill.md](restore-drill.md)).
- The access review ([access-and-secrets.md](access-and-secrets.md)).
- Certificates: `certbot certificates` shows none expiring within 30 days, and `certbot renew --dry-run` passes.
- Pending reboots: if `/var/run/reboot-required` exists, plan a reboot (below).
- Pending non-security packages: `apt list --upgradable`. Docker's packages are held and upgraded on their own (below).
- Disk health: the RAID is clean and `smartd` reports no new media errors.
- Security headers: `curl -sI https://my.minmatar.org` still shows Strict-Transport-Security, X-Content-Type-Options, X-Frame-Options and Referrer-Policy, and `Server: nginx` with no version (`proxy/reverse_proxy.conf` lists what each site sends). HSTS started at one day on 19 December 2026; raise it to a year (`max-age=31536000`) once a week has passed without problems.
- Leftovers: disabled nginx sites, unused volumes and old env backups from retired services are removed (with the IT owner's go-ahead, since removal can't be undone).

### Quarterly

- Images in `docker-compose-prod.yml`: check each pinned image for a newer release and for end of life (below), and open an issue for each upgrade due.
- The disaster recovery targets against the latest drill ([disaster-recovery.md](disaster-recovery.md)).

## Reboots

Security updates install on their own, but a new kernel or libc only takes effect after a reboot. Reboot in a quiet hour (late US time, outside major fleets), after a fresh nightly backup has reached offsite storage, with a second admin session open and the provider's rescue console ready. Everything comes back by itself: the Compose services have `restart: always`, and the host services are enabled in systemd. Afterwards, check the site, the API, voice, Metabase and the Amamake hub, and that the next backup checks in.

## Pinning and upgrades

Every image in `docker-compose-prod.yml` is pinned to a version, never `latest`, so a deploy or a reboot can't pull a new release by surprise. The images we build ourselves (`app`, `frontend`, `rust`, the workers, `bot`, the voice services) follow their Dockerfiles' base images (`FROM` lines), which are pinned to a release line.

| Image or package | Pinned to | Notes |
| --- | --- | --- |
| `metabase/metabase` | `v0.65.6.3` | The version production ran when the pin was added (December 2026). Metabase migrates its own database on upgrade, so take a backup first and upgrade one release at a time |
| `redis` | `7.4.12-alpine` | Celery broker (db 1), Django cache (db 2) and voice-auth (db 3). Upgraded from the end-of-life `6.0.9-alpine` in #3620; the data volume is kept, so the new version loads the existing `dump.rdb`. Copy the RDB before an upgrade and drain the Celery queues first |
| `traefik` (`edge`) | `v3.7.14` | Read the release notes for routing changes before upgrading; a broken `edge` takes the site down |
| `mumblevoip/mumble-server` | `v1.5.939` | Fleet voice. Check the Ice interface the voice service uses still matches before upgrading ([mumble-architecture.md](../mumble-architecture.md)) |
| Docker engine | Held in apt | Upgraded on its own, in its own window, with the previous packages kept so it can be rolled back. One change per window |
| MariaDB | The Ubuntu package | Major upgrades need a backup, a restore test of the new version, and the IT owner's go-ahead |

To upgrade a pinned image:

1. Read the release notes between the current and the new version.
2. For anything with data (Metabase, Redis, MariaDB), confirm a recent backup.
3. Change the pin in a pull request, saying what changes and how to roll back (put the old pin back and redeploy).
4. After the deploy, check the service and Sentry.

## Related

- [production-host.md](production-host.md): what runs where.
- [incident-response.md](incident-response.md): when a check finds something broken.
- [infrastructure-overview.md](infrastructure-overview.md): the whole system on one page.
