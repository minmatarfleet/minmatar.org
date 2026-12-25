"""DELETE /manage/systems/{solar_system_id} - stop delivering there."""

from django.db import transaction

from audit.helpers import record_change
from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.models import FreightSystem

PATH = "/manage/systems/{solar_system_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Remove a freight delivery system",
    "auth": AuthBearer(),
    "response": {204: None, 403: ErrorResponse, 404: ErrorResponse},
}


def delete_manage_system(request, solar_system_id: int):
    if not can_manage(request.user):
        return forbidden()
    system = FreightSystem.objects.filter(
        solar_system_id=solar_system_id
    ).first()
    if system is None:
        return 404, ErrorResponse.new("System not found")
    with transaction.atomic():
        system.delete()
        record_change(
            request.user,
            f"Freight system removed: {system.name}",
            screen="freight_routes",
        )
    return 204, None
