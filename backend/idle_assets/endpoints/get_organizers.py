from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters.identity import primary_refs_for_users
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.schemas import AssetOrganizerRow
from idle_assets.helpers.access import denied
from idle_assets.models import AssetOrganizer

PATH = "/organizers"
ROUTE_SPEC = {
    "response": {
        200: list[AssetOrganizerRow],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Who organizes the alliance's idle assets",
}


def get_organizers(request):
    refused = denied(request.user)
    if refused:
        return refused
    if not request.user.is_superuser:
        return 404, NOT_FOUND
    rows = list(AssetOrganizer.objects.select_related("user"))
    mains = primary_refs_for_users({row.user_id for row in rows})
    out = []
    for row in rows:
        pilot_id, name = mains.get(row.user_id, (0, row.user.username))
        out.append(
            AssetOrganizerRow(
                user_id=row.user_id, pilot_id=pilot_id, pilot_name=name
            )
        )
    return sorted(out, key=lambda row: row.pilot_name.lower())
