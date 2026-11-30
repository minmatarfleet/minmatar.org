"""DELETE /corporations/{corporation_id}/affiliations/{affiliation_id} -
take a corporation off an affiliation type's list
(corporations.affiliation.manage, #3004). Pilots follow at the next
affiliation update. Returns the corporation's affiliations."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.corporations.affiliations_payload import (
    affiliations_payload,
    load_corporation,
)
from eveonline.endpoints.corporations.schemas import CorporationAffiliations
from groups.helpers.corporation_affiliations import (
    can_manage_corporation_affiliations,
    set_listed,
)
from groups.models import AffiliationType

PATH = "corporations/{corporation_id}/affiliations/{affiliation_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "response": {
        200: CorporationAffiliations,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "Take a corporation off an affiliation type's list"
        " (corporations.affiliation.manage)"
    ),
}


def delete_corporation_affiliation(
    request, corporation_id: int, affiliation_id: int
):
    if not can_manage_corporation_affiliations(request.user):
        return 403, ErrorResponse(detail="Not authorised")
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    affiliation = AffiliationType.objects.filter(pk=affiliation_id).first()
    if affiliation is None:
        return 404, ErrorResponse(detail="Affiliation type not found")
    set_listed(corporation, affiliation, False, request.user)
    return affiliations_payload(corporation)
