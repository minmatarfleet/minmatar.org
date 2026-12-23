"""Start a battle report: the checks, the caps, the row and its build."""

import logging

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from battlereports.models import (
    BattleReport,
    BattleReportStatus,
    BattleReportVisibility,
)
from battlereports.services import access, sources, text

logger = logging.getLogger(__name__)

# Reports one pilot may have building at once.
MAX_BUILDING = 5
# Builds (new reports and rebuilds) one pilot may start in a day.
MAX_BUILDS_PER_DAY = 20


def claim_daily_build(user) -> bool:
    """Count one build against the pilot's day; False once the day is used up."""
    if getattr(settings, "API_THROTTLE_DISABLED", False):
        return True
    key = f"battlereports:builds:{user.id}:{timezone.now():%Y%m%d}"
    try:
        cache.add(key, 0, 25 * 60 * 60)
        return cache.incr(key) <= MAX_BUILDS_PER_DAY
    except Exception:  # pylint: disable=broad-exception-caught
        # The cache is down or the key expired between the calls: the cap
        # is a guard, so the build goes ahead (app/cache.py).
        logger.warning("Battle report build cap unavailable", exc_info=True)
        return True


def building_count(user) -> int:
    """The pilot's reports building now; a stalled build doesn't count."""
    return BattleReport.objects.filter(
        created_by=user,
        status=BattleReportStatus.PENDING,
        updated_at__gte=timezone.now() - BattleReport.BUILD_EXPIRES,
    ).count()


class CreateError(Exception):
    """A report that can't be started: the HTTP status and why."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def create_report(
    user,
    *,
    title: str = "",
    description: str = "",
    visibility: str = BattleReportVisibility.PUBLIC,
    fights: list[dict] | None = None,
    url: str | None = None,
    killmails: str | None = None,
) -> BattleReport:
    """Save the report and queue its build; raises ``CreateError``."""
    if not access.may_create(user):
        raise CreateError(403, "Battle reports are for fleet pilots.")
    if visibility not in BattleReportVisibility.values:
        raise CreateError(400, "Pick who can open the report.")
    if building_count(user) >= MAX_BUILDING:
        raise CreateError(
            429, "Wait for your other reports to finish building."
        )
    try:
        text.check(title, description)
        cleaned = sources.clean(fights=fights, url=url, killmails=killmails)
    except (text.TextError, sources.SourceError) as error:
        raise CreateError(400, str(error)) from error
    if not claim_daily_build(user):
        raise CreateError(429, "You have started the most reports for today.")
    report = BattleReport.objects.create(
        title=title.strip(),
        description=description.strip(),
        visibility=visibility,
        created_by=user,
        sources=cleaned,
    )
    # pylint: disable-next=import-outside-toplevel
    from battlereports.tasks import build_battle_report

    transaction.on_commit(lambda: build_battle_report.delay(report.id))
    return report
