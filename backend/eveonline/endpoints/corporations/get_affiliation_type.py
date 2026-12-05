"""GET /corporations/affiliation-types/{affiliation_id} - the corporations
on a type's list, what else is on it and the changes made from the site
(#3004)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.endpoints.corporations.schemas import AffiliationTypeDetail
from groups.helpers import affiliation_types as helpers
from groups.helpers.corporation_affiliations import (
    can_manage_corporation_affiliations,
)
from groups.models import AffiliationType

PATH = "affiliation-types/{affiliation_id}"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: AffiliationTypeDetail,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "An affiliation type's corporations"
        " (corporations.affiliation.manage)"
    ),
}


def get_affiliation_type(request, affiliation_id: int):
    if not can_manage_corporation_affiliations(request.user):
        return 403, ErrorResponse(detail="Not authorised")
    affiliation = AffiliationType.objects.filter(pk=affiliation_id).first()
    if affiliation is None:
        return 404, ErrorResponse(detail="Affiliation type not found")
    history = helpers.type_history(affiliation)
    primaries = primary_characters_for_users(
        {e.changed_by_id for e in history if e.changed_by_id}
    )
    return {
        "affiliation_id": affiliation.pk,
        "name": affiliation.group.name,
        "default": affiliation.default,
        "requires_trial": affiliation.requires_trial,
        "corporations": [
            {
                "corporation_id": corporation.corporation_id,
                "name": corporation.name,
                "ticker": corporation.ticker,
                "registered_pilots": pilots,
            }
            for corporation, pilots in helpers.listed_corporations(affiliation)
        ],
        "alliance_count": affiliation.alliances.count(),
        "faction_count": affiliation.factions.count(),
        "pilot_count": affiliation.characters.count(),
        "history": [
            {
                "corporation_name": e.corporation.name,
                "action": e.action,
                "changed_by": (
                    primaries[e.changed_by_id].character_name
                    if e.changed_by_id in primaries
                    else (e.changed_by.username if e.changed_by else None)
                ),
                "changed_at": e.changed_at,
            }
            for e in history
        ],
    }
