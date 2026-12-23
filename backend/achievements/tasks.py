"""Celery tasks. Pages only read what these store."""

from __future__ import annotations

from achievements.helpers import refresh, weekly
from app.celery import app
from campaigns.services.awards import award_ever_present


@app.task(exclusive=60 * 60)
def refresh_achievements() -> dict:
    """Deployments and fleet roles, for every pilot."""
    return {
        "deployments": refresh.refresh_deployments(),
        "roles": refresh.refresh_roles(),
        "ever_present": award_ever_present(),
    }


@app.task(exclusive=60 * 60)
def close_weekly_tops() -> dict:
    """The tops of every finished week not decided yet."""
    return {"given": weekly.close_finished_weeks()}
