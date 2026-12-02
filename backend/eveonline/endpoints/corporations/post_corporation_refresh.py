"""POST /corporations/{corporation_id}/refresh - re-read the corp from ESI."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import CorporationRefreshResponse
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.models import EveCorporation
from eveonline.tasks.corporations import refresh_corporation_on_request

PATH = "corporations/{corporation_id}/refresh"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: CorporationRefreshResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Refresh this corporation from ESI now (CEO and directors)",
}


def post_corporation_refresh(request, corporation_id: int):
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
    # The task's cooldown reads a corporation at most once per window, and
    # AppTask drops a copy that is already queued, so repeated clicks queue
    # one refresh. Inside the window nothing is queued.
    if refresh_corporation_on_request.cooling_down(corporation.corporation_id):
        return CorporationRefreshResponse(
            queued=False, esi_refreshed_at=corporation.esi_refreshed_at
        )
    refresh_corporation_on_request.apply_async(
        args=[corporation.corporation_id]
    )
    return CorporationRefreshResponse(
        queued=True, esi_refreshed_at=corporation.esi_refreshed_at
    )
