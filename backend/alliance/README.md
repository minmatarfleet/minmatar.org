# Alliance app

Alliance landing page, trial progress, and the alliance health snapshot.

The hourly `AllianceHealthSnapshot` holds MAP, quiet pilots, corp health, cohorts, and trial/leave hygiene. It has no page of its own (the `/alliance/health` dashboard was removed, and its URL redirects to Admin): the corporation pages, trial reports, standard fleet invites (onboarding buckets, `alliance/helpers/hygiene.py`) and the exit-survey giveback read it.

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

Community status changes (promote, leave, restore) go through the corporation Members tab (`alliance/helpers/status_change.py`); `alliance.health.executor` lets the People Team act alliance-wide, except to promote (`trial_promotion_rights`, `docs/auth/authorization.md`). Restore (single or bulk) returns a pilot on leave to the status they had before it, from the status history: a pilot put on leave from trial comes back on trial, everyone else (and anyone without that history, and alumni) comes back active. Promoting stays its own action. Each promote, leave and restore also DMs the pilot a short notice (`alliance/helpers/status_notice.py`, type `community.status_changed`), once per status history row; every notice names the pilot's own alliance corp (and the leave notice its CEO), even when a superuser or the People Team made the change from another corp's tab. A pilot whose main isn't in an alliance corp gets the tab's corp instead.

The snapshot's to-leave list (`classify_leave` in `helpers/hygiene.py`) never flags a pilot in their first 90 days in the alliance (`NEW_JOIN_GRACE_DAYS`, counted from the current alliance stint, so a returning pilot counts from when they rejoined): the pass judges a 90-day window they haven't had yet.

Leave pauses the trial clock (`helpers/trial_pause.py`): a trial pilot's day (`alliance_days` in the snapshot's trial rows, so the Trial tab, the Members-row trial bar and the too-early review gate) and the per-corp average trial length leave out the days they spent on leave taken from trial during the current trial. Each period runs from a trial → on leave move to the next move off leave, or to now while they are still on leave; leave from active doesn't count. The periods for every trial pilot come from one history query per snapshot.
