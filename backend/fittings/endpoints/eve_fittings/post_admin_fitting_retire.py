"""POST {int:fitting_id}/admin/retire - retire a fitting."""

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
from fittings.helpers.fitting_admin import admin_retire_fitting
from fittings.models import EveFitting

PATH = "{int:fitting_id}/admin/retire"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FittingAdminResponse, **ERRORS},
}


def post_admin_fitting_retire(request, fitting_id: int):
    """Retire (soft-delete) a fitting. It can be restored."""
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    admin_retire_fitting(request.user, fitting)
    return make_admin_response(admin_row(fitting_id))
