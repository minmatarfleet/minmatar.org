"""GET /corporations/{corporation_id}/refresh - when ESI last read the corp."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationRefreshStatusResponse,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.models import EveCorporation

PATH = "corporations/{corporation_id}/refresh"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: CorporationRefreshStatusResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "When this corporation was last read from ESI (CEO and directors)",
}


def get_corporation_refresh(request, corporation_id: int):
    corporation = (
        EveCorporation.objects.select_related("ceo")
        .prefetch_related("directors")
        .filter(corporation_id=corporation_id)
        .first()
    )
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    return CorporationRefreshStatusResponse(
        esi_refreshed_at=corporation.esi_refreshed_at
    )
