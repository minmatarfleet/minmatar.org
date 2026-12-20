"""POST admin - create a fitting."""

from authentication import AuthBearer
from fittings.endpoints.eve_fittings.admin_common import (
    ERRORS,
    NOT_ADMIN,
    make_admin_response,
)
from fittings.endpoints.eve_fittings.admin_schemas import (
    FittingAdminBody,
    FittingAdminResponse,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.fitting_admin import admin_create_fitting
from fittings.helpers.fitting_specs import SpecError

PATH = "admin"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FittingAdminResponse, **ERRORS},
}


def post_admin_fitting(request, payload: FittingAdminBody):
    """Create a fitting from EFT, with refits, substitutions and pods."""
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    try:
        fitting = admin_create_fitting(request.user, payload)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return make_admin_response(fitting)
