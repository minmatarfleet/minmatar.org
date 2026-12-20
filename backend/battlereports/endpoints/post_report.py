"""POST /api/brs — create a battle report and queue its build."""

import logging

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer

from battlereports.endpoints import schemas, serializers
from battlereports.endpoints.base import router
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


@router.post(
    "",
    response={
        201: schemas.BattleReportListItem,
        400: ErrorResponse,
        403: ErrorResponse,
        429: ErrorResponse,
    },
    auth=AuthBearer(),
)
def post_battle_report(request, payload: schemas.BattleReportCreateRequest):
    """Pilots with ``fleets.view`` (Alliance, Associate and Militia by
    default) create reports. The killmails are
    pulled in the background; the link works straight away."""
    user = request.user
    if not access.may_create(user):
        return 403, {"detail": "Battle reports are for fleet pilots."}
    if payload.visibility not in BattleReportVisibility.values:
        return 400, {"detail": "Pick who can open the report."}
    if building_count(user) >= MAX_BUILDING:
        return 429, {
            "detail": "Wait for your other reports to finish building."
        }
    try:
        text.check(payload.title, payload.description)
    except text.TextError as error:
        return 400, {"detail": str(error)}
    try:
        cleaned = sources.clean(
            fights=[fight.model_dump() for fight in payload.fights],
            url=payload.url,
            killmails=payload.killmails,
        )
    except sources.SourceError as error:
        return 400, {"detail": str(error)}
    if not claim_daily_build(user):
        return 429, {"detail": "You have started the most reports for today."}
    report = BattleReport.objects.create(
        title=payload.title.strip(),
        description=payload.description.strip(),
        visibility=payload.visibility,
        created_by=user,
        sources=cleaned,
    )
    # pylint: disable-next=import-outside-toplevel
    from battlereports.tasks import build_battle_report

    transaction.on_commit(lambda: build_battle_report.delay(report.id))
    return 201, serializers.list_item(report, user, {}, {})
