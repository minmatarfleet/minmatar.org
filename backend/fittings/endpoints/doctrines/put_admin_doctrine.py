"""PUT {int:doctrine_id}/admin - save a doctrine."""

from authentication import AuthBearer
from fittings.endpoints.doctrines.admin_common import ERRORS, admin_action
from fittings.endpoints.doctrines.admin_schemas import DoctrineAdminBody
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.helpers.doctrine_admin import admin_update_doctrine

PATH = "{int:doctrine_id}/admin"
METHOD = "put"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: DoctrineResponse, **ERRORS},
}


def put_admin_doctrine(request, doctrine_id: int, payload: DoctrineAdminBody):
    return admin_action(request, doctrine_id, admin_update_doctrine, payload)
