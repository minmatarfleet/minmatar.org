# Backup job

Files for the production database backup job. How the backups work and how to restore them is in [docs/operations/backups.md](../../docs/operations/backups.md) and [docs/operations/restore-runbook.md](../../docs/operations/restore-runbook.md).

| File | What it is |
| --- | --- |
| `config.example` | Every setting the job reads, with placeholder values only. |

The job's scripts and its cron and systemd files are on the production server only (`/etc/cron.d/` and the job's own folder), with a copy in the team's private operations notes. They hold no secrets, but they name storage and monitors, so they are not committed here. [production-host.md](../../docs/operations/production-host.md) lists the scheduled jobs.

## Real configuration lives only on the server

The filled-in config (storage location, upload credential, encryption public key, monitoring settings) exists only on the production server, readable only by the account that runs the job. `infra/backup/config` and `*.env` are gitignored so a real copy cannot be committed by accident. Schedules, retention and alert thresholds are set on the server too; anything in this folder that looks like one is a placeholder or a marked example.

The restore credential and the private decryption key are never on the server or in this repository.
