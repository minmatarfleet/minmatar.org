"""GET admin/retired - retired doctrines."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.endpoints.doctrines.admin_common import NOT_ADMIN
from fittings.endpoints.eve_fittings.admin_schemas import RetiredItemResponse
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.doctrine_specs import never_approved
from fittings.models import EveDoctrine

PATH = "admin/retired"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[RetiredItemResponse], 403: ErrorResponse},
}


def get_admin_retired_doctrines(request):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    return [
        {
            "id": doctrine.pk,
            "name": doctrine.name,
            "retired_at": doctrine.deleted.isoformat(),
        }
        for doctrine in EveDoctrine.deleted_objects.all().order_by("name")
        if not never_approved(doctrine)
    ]
