"""POST /api/brs — create a battle report and queue its build."""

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

# Reports one pilot may have building at once.
MAX_BUILDING = 5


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
