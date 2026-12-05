# Alliance app

Staff alliance health dashboard (`/alliance/health`) and API (`/api/alliance/health/`).

Endpoints: `overview`, `attention`, `trials`, `leave`, `corporations`, `cohorts`.
Hourly snapshot includes MAP, quiet pilots, corp health, cohorts, and trial/leave hygiene.

## Bulk status changes

`POST /api/eveonline/corporations/corporations/{id}/members/status/bulk` promotes, puts on leave or restores up to 50 members picked on a corporation's Members tab (`helpers/bulk_status.py`), with the same rights as the single buttons. The request checks every member and answers at once with `queued`, `denied`, `not_found`, `skipped`, `duplicate` or `no_discord` (leave and restore add a Discord role, so a pilot without a linked Discord can't be changed).

Each `queued` member is one `alliance.tasks.apply_status_change` task on the `community` queue, because the Discord role sync is too slow for a request. The task checks the actor's right again, does nothing if the change no longer applies, rolls the member back if Discord refuses, and retries that three times with backoff. The reply is not updated afterwards: the Members tab shows what happened, and a change that still fails reaches Sentry. The snapshot patch locks the snapshot row, because these tasks run side by side.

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
