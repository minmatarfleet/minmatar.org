"""POST /api/brs/{slug}/rebuild — pull the killmails again."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer

from battlereports.endpoints import schemas, serializers
from battlereports.endpoints.base import router
from battlereports.endpoints.helpers import managed
from battlereports.endpoints.post_report import (
    MAX_BUILDING,
    building_count,
    claim_daily_build,
)
from battlereports.models import BattleReportStatus

# A rebuild walks zKillboard again; one every few minutes is plenty.
REBUILD_COOLDOWN = timedelta(minutes=10)


@router.post(
    "/{slug}/rebuild",
    response={
        200: schemas.BattleReportResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        429: ErrorResponse,
    },
    auth=AuthBearer(),
)
def post_battle_report_rebuild(request, slug: str):
    """Late killmails are added; the mails already in the report, and the
    sides the creator set, are kept. The report stays readable while it
    rebuilds."""
    report, error = managed(request, slug)
    if error:
        return error
    if report.status == BattleReportStatus.PENDING and not report.stalled:
        return 429, {"detail": "It's already building."}
    if report.built_at and report.built_at > timezone.now() - REBUILD_COOLDOWN:
        return 429, {
            "detail": "It was rebuilt a moment ago. Try again in a few "
            "minutes."
        }
    if building_count(request.user) >= MAX_BUILDING:
        return 429, {
            "detail": "Wait for your other reports to finish building."
        }
    if not claim_daily_build(request.user):
        return 429, {"detail": "You have started the most builds for today."}
    report.status = BattleReportStatus.PENDING
    report.error = ""
    report.save(update_fields=["status", "error", "updated_at"])
    # pylint: disable-next=import-outside-toplevel
    from battlereports.tasks import build_battle_report

    transaction.on_commit(lambda: build_battle_report.delay(report.id))
    return serializers.full(report, request.user)
