"""GET /api/alliance/health/corporations"""

from alliance.endpoints.health.helpers import (
    require_health_view,
    require_snapshot,
)
from alliance.endpoints.health.schemas import (
    HealthCorporationsResponse,
    corporations_from_payload,
)
from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveCorporation

PATH = "corporations"
METHOD = "get"

ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: HealthCorporationsResponse,
        403: ErrorResponse,
        503: ErrorResponse,
    },
}


def get_health_corporations(request):
    denied = require_health_view(request.user)
    if denied:
        return denied
    snap, err = require_snapshot()
    if err:
        return err
    response = corporations_from_payload(snap.payload)
    standings = dict(
        EveCorporation.objects.filter(
            corporation_id__in=[
                row.corporation_id for row in response.corporations
            ],
            minmatar_standing__isnull=False,
        ).values_list("corporation_id", "minmatar_standing")
    )
    for row in response.corporations:
        row.minmatar_standing = standings.get(row.corporation_id)
    return response
