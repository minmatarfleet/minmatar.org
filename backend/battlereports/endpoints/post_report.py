"""POST /api/brs — create a battle report and queue its build."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from battlereports.endpoints import schemas, serializers
from battlereports.endpoints.base import router
from battlereports.services.create import CreateError, create_report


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
    try:
        report = create_report(
            request.user,
            title=payload.title,
            description=payload.description,
            visibility=payload.visibility,
            fights=[fight.model_dump() for fight in payload.fights],
            url=payload.url,
            killmails=payload.killmails,
        )
    except CreateError as error:
        return error.status, {"detail": error.detail}
    return 201, serializers.list_item(report, request.user, {}, {})
