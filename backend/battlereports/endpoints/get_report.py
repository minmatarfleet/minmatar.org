"""GET /api/brs/{slug} — one battle report, split into sides."""

from app.errors import ErrorResponse
from authentication import AuthLenient

from battlereports.endpoints import schemas, serializers
from battlereports.endpoints.base import router
from battlereports.endpoints.helpers import visible


@router.get(
    "/{slug}",
    response={
        200: schemas.BattleReportResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthLenient(),
)
def get_battle_report(request, slug: str):
    """Anyone opens a public report. A members-only one answers 403 to a
    signed-out visitor and 404 to a signed-in non-member."""
    report, error = visible(request, slug)
    if error:
        return error
    return serializers.full(report, request.user)
