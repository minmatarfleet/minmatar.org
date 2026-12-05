"""GET /corporations/affiliation-types - every affiliation type, highest
priority first (#3004)."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import AffiliationTypeSummary
from groups.helpers import affiliation_types as helpers
from groups.helpers.corporation_affiliations import (
    can_manage_corporation_affiliations,
)

PATH = "affiliation-types"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: List[AffiliationTypeSummary],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": ("Affiliation types" " (corporations.affiliation.manage)"),
}


def get_affiliation_types(request):
    if not can_manage_corporation_affiliations(request.user):
        return 403, ErrorResponse(detail="Not authorised")
    return [
        {
            "affiliation_id": a.pk,
            "name": a.group.name,
            "description": a.description,
            "priority": a.priority,
            "default": a.default,
            "requires_trial": a.requires_trial,
            "corporation_count": a.corporation_count,
        }
        for a in helpers.affiliation_types()
    ]
