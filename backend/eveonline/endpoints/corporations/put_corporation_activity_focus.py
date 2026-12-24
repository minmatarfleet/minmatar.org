"""PUT /corporations/{corporation_id}/activity_focus - what the Members tab
measures: PvP, mining or both (CEO and directors, #3266)."""

from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationActivityFocus,
    CorporationActivityFocusUpdate,
    CorporationPageTextError,
)
from eveonline.helpers.corporations.page_text import editable_corporation
from manage_hub.changes import saving

PATH = "corporations/{corporation_id}/activity_focus"
METHOD = "put"
ROUTE_SPEC = {
    "response": {
        200: CorporationActivityFocus,
        403: CorporationPageTextError,
        404: CorporationPageTextError,
    },
    "auth": AuthBearer(),
    "summary": "Choose what the Members tab measures: PvP, mining or both (CEO and directors)",
}


def put_corporation_activity_focus(
    request, corporation_id: int, payload: CorporationActivityFocusUpdate
):
    corporation, error = editable_corporation(request.user, corporation_id)
    if error:
        return error
    corporation.activity_focus = payload.activity_focus
    with saving(request.user, corporation):
        corporation.save(update_fields=["activity_focus"])
    return {"activity_focus": corporation.activity_focus}
