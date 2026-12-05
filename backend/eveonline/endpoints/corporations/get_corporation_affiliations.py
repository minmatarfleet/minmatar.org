"""GET /corporations/{corporation_id}/affiliations - the affiliation types
the corporation matches, its generated groups and the change history
(corporations.affiliation.manage, #3004)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.corporations.affiliations_payload import (
    affiliations_payload,
    load_corporation,
)
from eveonline.endpoints.corporations.schemas import CorporationAffiliations
from groups.helpers.corporation_affiliations import (
    can_manage_corporation_affiliations,
)

PATH = "corporations/{corporation_id}/affiliations"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: CorporationAffiliations,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "A corporation's affiliation types"
        " (corporations.affiliation.manage)"
    ),
}


def get_corporation_affiliations(request, corporation_id: int):
    if not can_manage_corporation_affiliations(request.user):
        return 403, ErrorResponse(detail="Not authorised")
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    return affiliations_payload(corporation)
