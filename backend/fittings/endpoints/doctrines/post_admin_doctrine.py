"""POST admin - create a doctrine."""

from authentication import AuthBearer
from fittings.endpoints.doctrines.admin_common import (
    ERRORS,
    NOT_ADMIN,
    admin_response,
)
from fittings.endpoints.doctrines.admin_schemas import DoctrineAdminBody
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.doctrine_admin import admin_create_doctrine
from fittings.helpers.fitting_specs import SpecError

PATH = "admin"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: DoctrineResponse, **ERRORS},
}


def post_admin_doctrine(request, payload: DoctrineAdminBody):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    try:
        doctrine = admin_create_doctrine(request.user, payload)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return admin_response(doctrine.pk, request.user)
