"""POST {int:doctrine_id}/admin/retire - retire a doctrine."""

from authentication import AuthBearer
from fittings.endpoints.doctrines.admin_common import ERRORS, admin_action
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.helpers.doctrine_admin import admin_retire_doctrine

PATH = "{int:doctrine_id}/admin/retire"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: DoctrineResponse, **ERRORS},
}


def post_admin_doctrine_retire(request, doctrine_id: int):
    return admin_action(request, doctrine_id, admin_retire_doctrine)
