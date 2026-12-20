"""POST {int:fitting_id}/admin/restore - restore a retired fitting."""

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
from fittings.helpers.fitting_admin import admin_restore_fitting
from fittings.helpers.fitting_specs import SpecError

PATH = "{int:fitting_id}/admin/restore"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FittingAdminResponse, **ERRORS},
}


def post_admin_fitting_restore(request, fitting_id: int):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = admin_row(fitting_id)
    if fitting is None or fitting.deleted is None:
        return 404, NOT_FOUND
    try:
        admin_restore_fitting(request.user, fitting)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return make_admin_response(admin_row(fitting_id))
