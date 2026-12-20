import logging

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction

from app.celery import app
from alliance.helpers.access import can_mutate_status
from alliance.helpers.health import save_snapshot
from alliance.helpers.landing_pulse import FAST, build_fast
from alliance.helpers.landing_week import WEEK, build_week
from alliance.helpers.snapshot_retention import (
    prune_alliance_health_snapshots,
)
from alliance.helpers.status_change import (
    change_community_status,
    members_tab_reason,
)
from alliance.helpers.status_notice import notify_status_change
from discord.exceptions import DiscordRoleAssignmentError
from eveonline.helpers.corporations.permissions import (
    can_promote_corporation_trials,
)
from eveonline.models import EveCorporation
from groups.helpers import is_self_promotion, promote_from_trial
from groups.models import UserCommunityStatus

logger = logging.getLogger(__name__)


@app.task(name="alliance.tasks.refresh_alliance_health_snapshot")
def refresh_alliance_health_snapshot():
    """Recompute and persist alliance health rollup."""
    snap = save_snapshot()
    return {"id": snap.id, "computed_at": snap.computed_at.isoformat()}


@app.task(name="alliance.tasks.prune_alliance_health_snapshots")
def prune_alliance_health_snapshots_task(dry_run: bool = False):
    """Keep every snapshot from the last 35 days, then one per day.

    Deleting needs ALLIANCE_HEALTH_SNAPSHOT_PRUNE_ENABLED; until then the
    task deletes nothing (a dry run still reports the count).
    """
    enabled = getattr(
        settings, "ALLIANCE_HEALTH_SNAPSHOT_PRUNE_ENABLED", False
    )
    if not enabled and not dry_run:
        logger.info(
            "Alliance health snapshot prune skipped: "
            "ALLIANCE_HEALTH_SNAPSHOT_PRUNE_ENABLED is off"
        )
        return 0
    return prune_alliance_health_snapshots(dry_run=dry_run)


@app.task(
    name="alliance.tasks.warm_landing_pages",
    expires=110,
    exclusive=5 * 60,
)
def warm_landing_pages():
    """Rebuild the landing page's week table and Live band every two minutes,
    so new kills show within minutes and no visitor waits on a cold build
    (the week values every kill of seven days: seconds of work)."""
    WEEK.store(build_week())
    FAST.store(build_fast())


@app.task(
    name="alliance.tasks.apply_status_change",
    exclusive=5 * 60,
    autoretry_for=(DiscordRoleAssignmentError,),
    retry_backoff=60,
    max_retries=3,
)
def apply_status_change(
    actor_id: int, user_id: int, action: str, corporation_id: int
):
    """One member of a bulk status change (#3000), the way the single button
    does it, with the actor's right checked again now. Safe to run twice."""
    users = User.objects.in_bulk([actor_id, user_id])
    actor, target = users.get(actor_id), users.get(user_id)
    corporation = EveCorporation.objects.filter(
        corporation_id=corporation_id
    ).first()
    if (
        actor is None
        or target is None
        or corporation is None
        or not actor.is_active
    ):
        return "gone"
    reason = members_tab_reason(action, corporation.ticker)
    # Discord role sync fails closed: roll the whole member back with it.
    with transaction.atomic():
        if action == "promote":
            if (
                not can_promote_corporation_trials(actor, corporation)
                or not can_mutate_status(actor, target)
                or is_self_promotion(actor, target)
                or not promote_from_trial(target, actor, reason)
            ):
                logger.info("Bulk promote skipped for user %s", user_id)
                return "skipped"
            notify_status_change(
                target,
                UserCommunityStatus.STATUS_TRIAL,
                UserCommunityStatus.STATUS_ACTIVE,
                corporation,
            )
            return "updated"
        result = change_community_status(
            actor, target, action, reason, corporation=corporation
        )
    if result.error:
        logger.info(
            "Bulk status %s skipped for user %s: %s",
            action,
            user_id,
            result.error,
        )
        return result.error
    return "updated"
