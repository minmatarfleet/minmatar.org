"""GET /corporations/affiliation-types/{affiliation_id}/impact - what adding
or removing a corporation would do to its registered pilots at the next
affiliation update. Changes nothing (#3004)."""

from typing import Literal

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import AffiliationImpact
from eveonline.helpers.corporations.affiliations_payload import (
    load_corporation,
)
from groups.helpers import affiliation_types as helpers
from groups.helpers.corporation_affiliations import (
    can_manage_corporation_affiliations,
)
from groups.models import AffiliationType

PATH = "affiliation-types/{affiliation_id}/impact"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: AffiliationImpact,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "Impact of an affiliation change" " (corporations.affiliation.manage)"
    ),
}


def get_affiliation_type_impact(
    request,
    affiliation_id: int,
    corporation_id: int,
    action: Literal["add", "remove"],
):
    if not can_manage_corporation_affiliations(request.user):
        return 403, ErrorResponse(detail="Not authorised")
    affiliation = AffiliationType.objects.filter(pk=affiliation_id).first()
    if affiliation is None:
        return 404, ErrorResponse(detail="Affiliation type not found")
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    return helpers.impact(affiliation, corporation, action == "add")
