"""Get group config (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    _config_body,
    _group,
    _refuse_unless_configure,
)

router = Router()


@router.get(
    "/groups/{group_id}/config",
    summary="A group's join rules, switches and granted features "
    "(tribes.configure).",
    response={
        200: schemas.GroupConfigSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def get_group_config(request, group_id: int):
    if refused := _refuse_unless_configure(request):
        return refused
    group = _group(group_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    return 200, _config_body(group, request.user)
