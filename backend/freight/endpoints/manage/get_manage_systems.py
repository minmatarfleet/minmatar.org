"""GET /manage/systems - the delivery system bank."""

from typing import List

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    ManageFreightSystem,
    manage_system_schema,
)
from freight.models import FreightSystem

PATH = "/manage/systems"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Freight delivery systems for the editor",
    "auth": AuthBearer(),
    "response": {200: List[ManageFreightSystem], 403: ErrorResponse},
}


def get_manage_systems(request):
    if not can_manage(request.user):
        return forbidden()
    return 200, [
        manage_system_schema(system)
        for system in FreightSystem.objects.filter(active=True)
    ]
