"""POST {int:doctrine_id}/admin/protection - set a doctrine's protection level."""

from authentication import AuthBearer
from fittings.endpoints.doctrines.admin_common import ERRORS, admin_action
from fittings.endpoints.doctrines.admin_schemas import ProtectionBody
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.helpers.doctrine_admin import admin_set_protection

PATH = "{int:doctrine_id}/admin/protection"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: DoctrineResponse, **ERRORS},
}


def post_admin_doctrine_protection(
    request, doctrine_id: int, payload: ProtectionBody
):
    """Set the doctrine's protection level (its type)."""
    return admin_action(
        request, doctrine_id, admin_set_protection, payload.type
    )
