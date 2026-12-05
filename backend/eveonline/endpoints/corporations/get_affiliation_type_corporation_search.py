"""GET /corporations/affiliation-types/{affiliation_id}/corporation-search -
known corporations not yet on the type's list (#3004)."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    AffiliationCorporationMatch,
)
from groups.helpers import affiliation_types as helpers
from groups.helpers.corporation_affiliations import (
    can_manage_corporation_affiliations,
)
from groups.models import AffiliationType

PATH = "affiliation-types/{affiliation_id}/corporation-search"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: List[AffiliationCorporationMatch],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "Corporations to add to an affiliation type"
        " (corporations.affiliation.manage)"
    ),
}


def get_affiliation_type_corporation_search(
    request, affiliation_id: int, q: str = ""
):
    if not can_manage_corporation_affiliations(request.user):
        return 403, ErrorResponse(detail="Not authorised")
    affiliation = AffiliationType.objects.filter(pk=affiliation_id).first()
    if affiliation is None:
        return 404, ErrorResponse(detail="Affiliation type not found")
    return [
        {
            "corporation_id": c.corporation_id,
            "name": c.name,
            "ticker": c.ticker,
        }
        for c in helpers.search_corporations(affiliation, q)
    ]
