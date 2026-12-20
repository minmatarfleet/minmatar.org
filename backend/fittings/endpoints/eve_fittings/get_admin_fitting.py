"""GET {int:fitting_id}/admin - a fitting as the admin editor loads it."""

from authentication import AuthBearer
from fittings.endpoints.eve_fittings.admin_common import (
    ERRORS,
    NOT_ADMIN,
    NOT_FOUND,
    admin_row,
    make_admin_response,
)
from fittings.endpoints.eve_fittings.admin_schemas import FittingAdminResponse
from fittings.helpers.admin_access import can_admin_fittings

PATH = "{int:fitting_id}/admin"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FittingAdminResponse, **ERRORS},
}


def get_admin_fitting(request, fitting_id: int):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = admin_row(fitting_id)
    if fitting is None:
        return 404, NOT_FOUND
    return make_admin_response(fitting)
