"""DELETE /manage/service-corporations/{corporation_id} - stop at-cost hauls."""

from django.db import transaction
from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.models import FreightServiceCorporation
from manage_hub.changes import removed

PATH = "/manage/service-corporations/{corporation_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Remove a corporation from corporation service",
    "auth": AuthBearer(),
    "response": {204: None, 403: ErrorResponse, 404: ErrorResponse},
}


def delete_manage_service_corporation(request, corporation_id: int):
    if not can_manage(request.user):
        return forbidden()
    row = FreightServiceCorporation.objects.filter(
        corporation_id=corporation_id
    ).first()
    if row is None:
        return 404, ErrorResponse.new("Corporation not found")
    with transaction.atomic():
        removed(
            request.user,
            row,
            f"Freight corporation service removed: {row.name}",
        )
        row.delete()
    return 204, None
