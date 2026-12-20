"""Put requirement lock (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    _lock,
    _refuse_unless_configure,
)
from tribes.models import TribeGroupRequirement

router = Router()


@router.put(
    "/groups/{group_id}/requirements/{requirement_id}/lock",
    summary="Lock or unlock a requirement; chiefs can't change a locked "
    "one (tribes.configure).",
    response={
        200: schemas.LockOut,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def put_requirement_lock(
    request, group_id: int, requirement_id: int, payload: schemas.LockIn
):
    if refused := _refuse_unless_configure(request):
        return refused
    requirement = (
        TribeGroupRequirement.objects.select_related("tribe_group__tribe")
        .filter(pk=requirement_id, tribe_group_id=group_id)
        .first()
    )
    if requirement is None:
        return 404, ErrorResponse(detail="Requirement not found.")
    return _lock(request, requirement, payload)
