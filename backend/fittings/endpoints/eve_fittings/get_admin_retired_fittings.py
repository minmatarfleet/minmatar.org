"""GET admin/retired - retired fittings."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.endpoints.eve_fittings.admin_common import NOT_ADMIN
from fittings.endpoints.eve_fittings.admin_schemas import RetiredItemResponse
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.fitting_specs import never_approved
from fittings.models import EveFitting

PATH = "admin/retired"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[RetiredItemResponse], 403: ErrorResponse},
}


def get_admin_retired_fittings(request):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    rows = [
        fitting
        for fitting in EveFitting.deleted_objects.all().order_by("name")
        if not never_approved(fitting)
    ]
    return [
        {
            "id": fitting.pk,
            "name": fitting.name,
            "retired_at": fitting.deleted.isoformat(),
        }
        for fitting in rows
    ]
