"""PUT {int:fitting_id}/skill-overrides - replace a fitting's skill overrides."""

from authentication import AuthBearer
from fittings.endpoints.eve_fittings.admin_common import (
    ERRORS,
    NOT_ADMIN,
    NOT_FOUND,
    make_admin_response,
)
from fittings.endpoints.eve_fittings.admin_schemas import (
    FittingAdminResponse,
    SkillOverridesBody,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.fitting_admin import admin_set_skill_overrides
from fittings.helpers.fitting_specs import SpecError
from fittings.models import EveFitting

PATH = "{int:fitting_id}/skill-overrides"
METHOD = "put"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FittingAdminResponse, **ERRORS},
}


def put_fitting_skill_overrides(
    request, fitting_id: int, payload: SkillOverridesBody
):
    """Replace a fitting's skill overrides (and optionally its fleet job)."""
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    try:
        fitting = admin_set_skill_overrides(
            request.user, fitting, payload.overrides, payload.capability
        )
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return make_admin_response(fitting)
