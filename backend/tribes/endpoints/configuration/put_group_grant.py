"""Put group grant (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    _group,
    _refuse_unless_configure,
)
from tribes.endpoints.structure_errors import run
from tribes.helpers import config

router = Router()


@router.put(
    "/groups/{group_id}/grants",
    summary="Give a pilot feature to the group's members, or take it away "
    "(tribes.configure).",
    response={
        200: list[schemas.GrantSchema],
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    auth=AUTH,
)
def put_group_grant(request, group_id: int, payload: schemas.GrantIn):
    if refused := _refuse_unless_configure(request):
        return refused
    group = _group(group_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    error, _ = run(
        lambda: config.set_grant(
            request.user, group, payload.code, payload.granted
        )
    )
    if error:
        return error
    return 200, config.group_grants(group)
