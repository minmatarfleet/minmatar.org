"""GET /api/brs — recent battle reports, or the viewer's own."""

from typing import List

from authentication import AuthLenient
from eveonline.helpers.characters.identity import primary_characters_for_users

from battlereports.endpoints import schemas, serializers
from battlereports.endpoints.base import router
from battlereports.models import (
    BattleReport,
    BattleReportStatus,
    BattleReportVisibility,
)
from battlereports.services import access

MAX_LIMIT = 100


@router.get(
    "", response={200: List[schemas.BattleReportListItem]}, auth=AuthLenient()
)
def get_battle_reports(
    request, mine: bool = False, q: str = "", limit: int = 30, offset: int = 0
):
    """Newest first. ``mine`` lists the viewer's own, built or not; the
    recent list holds ready reports the viewer may open."""
    user = request.user
    reports = BattleReport.objects.select_related("created_by").order_by(
        "-created_at"
    )
    if mine:
        if not access.signed_in(user):
            return []
        reports = reports.filter(created_by=user)
    else:
        reports = reports.filter(status=BattleReportStatus.READY)
        if not access.is_member(user):
            reports = reports.filter(visibility=BattleReportVisibility.PUBLIC)
    if q.strip():
        reports = reports.filter(title__icontains=q.strip())
    limit = max(1, min(limit, MAX_LIMIT))
    page = list(reports[max(0, offset) : max(0, offset) + limit])
    mains = primary_characters_for_users(
        report.created_by_id for report in page if report.created_by_id
    )
    return [serializers.list_item(report, user, mains) for report in page]
