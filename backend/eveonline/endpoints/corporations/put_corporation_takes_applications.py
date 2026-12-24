"""PUT /corporations/{corporation_id}/takes_applications - open or close the
corporation to new applications (CEO and directors)."""

from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationPageTextError,
    CorporationTakesApplications,
    CorporationTakesApplicationsUpdate,
)
from eveonline.helpers.corporations.page_text import editable_corporation
from manage_hub.changes import saving

PATH = "corporations/{corporation_id}/takes_applications"
METHOD = "put"
ROUTE_SPEC = {
    "response": {
        200: CorporationTakesApplications,
        403: CorporationPageTextError,
        404: CorporationPageTextError,
    },
    "auth": AuthBearer(),
    "summary": "Open or close the corporation to new applications (CEO and directors)",
}


def put_corporation_takes_applications(
    request, corporation_id: int, payload: CorporationTakesApplicationsUpdate
):
    corporation, error = editable_corporation(request.user, corporation_id)
    if error:
        return error
    corporation.recruitment_active = payload.recruitment_active
    with saving(request.user, corporation):
        corporation.save(update_fields=["recruitment_active"])
    return {"recruitment_active": corporation.recruitment_active}
