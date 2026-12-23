"""PUT "/{tribe_id}/groups/{group_id}/chief-target".

How many chiefs a group wants (the tribe chief, or structure managers).
"""

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.chief_assign.schemas import (
    ChiefTargetRequest,
    ChiefTargetSchema,
)
from tribes.helpers.chiefs import ChiefVolunteerError, set_chief_target
from tribes.models import TribeGroup

PATH = "/{tribe_id}/groups/{group_id}/chief-target"
METHOD = "put"
ROUTE_SPEC = {
    "summary": "Set how many chiefs a group wants (its tribe chief, or "
    "tribes.structure.manage).",
    "description": "Members see open seats while the group has fewer.",
    "response": {
        200: ChiefTargetSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}

router = Router(tags=["Tribes - Chiefs"])


def put_group_chief_target(
    request, tribe_id: int, group_id: int, payload: ChiefTargetRequest
):
    tribe_group = (
        TribeGroup.objects.select_related("tribe")
        .filter(pk=group_id, tribe_id=tribe_id)
        .first()
    )
    if tribe_group is None:
        return 404, ErrorResponse(detail="Group not found.")
    try:
        tribe_group = set_chief_target(
            request.user, tribe_group, payload.chief_target
        )
    except ChiefVolunteerError as exc:
        return exc.status_code, ErrorResponse(detail=str(exc))
    return 200, {
        "tribe_group_id": tribe_group.pk,
        "chief_target": tribe_group.chief_target,
    }


router.put(PATH, **ROUTE_SPEC)(put_group_chief_target)
