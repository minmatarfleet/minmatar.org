"""POST {int:doctrine_id}/admin/restore - restore a retired doctrine."""

from authentication import AuthBearer
from fittings.endpoints.doctrines.admin_common import ERRORS, admin_action
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.helpers.doctrine_admin import admin_restore_doctrine

PATH = "{int:doctrine_id}/admin/restore"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: DoctrineResponse, **ERRORS},
}


def post_admin_doctrine_restore(request, doctrine_id: int):
    return admin_action(request, doctrine_id, admin_restore_doctrine)
