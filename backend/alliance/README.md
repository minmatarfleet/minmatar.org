# Alliance app

Staff alliance health dashboard (`/alliance/health`) and API (`/api/alliance/health/`).

Endpoints: `overview`, `attention`, `trials`, `leave`, `corporations`, `cohorts`.
Hourly snapshot includes MAP, quiet pilots, corp health, cohorts, and trial/leave hygiene.

## Bulk status changes

`POST /api/alliance/health/status/bulk` promotes, puts on leave or restores up to 50 pilots (`helpers/bulk_status.py`). The request checks every line and answers at once with `queued`, `denied`, `not_found`, `skipped`, `duplicate` or `no_discord` (leave and restore add a Discord role, so a pilot without a linked Discord can't be changed). A pasted CSV with a header line keeps each row's `reason`; rows without one get the typed reason.

Each `queued` pilot is one `alliance.tasks.apply_status_change` task on the `community` queue, because the Discord role sync is too slow for a request. The task checks the actor's right again, does nothing if the pilot already has the status, rolls the pilot back if Discord refuses, and retries that three times with backoff. The reply is not updated afterwards: the pilot list and `GET status/history` show what happened, and a change that still fails reaches Sentry. The snapshot patch locks the snapshot row, because these tasks run side by side.

## Deploy

```bash
cd backend
pipenv run python manage.py migrate alliance
pipenv run python manage.py sync_pilot_features
pipenv run python manage.py refresh_alliance_health
```

Celery beat refreshes the snapshot hourly (`alliance.tasks.refresh_alliance_health_snapshot` at minute 25).

Permission `alliance.view_alliancehealth` is granted to **People Team**, **Technology Team**, and **Tribe - Chief** by migration `0002`. Feature code: `alliance.health`.

Trial/leave lists are read-only on the dashboard. Apply status changes via admin bulk-upload after review. CSV export: `GET /api/alliance/health/trials?bucket=approve&format=csv` and `GET /api/alliance/health/leave?format=csv`.
