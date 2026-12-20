"""Post group step down (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    STEP_DOWN_RESPONSES,
    _group,
    _step_down,
)

router = Router()


@router.post(
    "/{tribe_id}/groups/{group_id}/chief/step-down",
    summary="Leave your chief seat in the group, and put a member forward "
    "for the executor to appoint.",
    response=STEP_DOWN_RESPONSES,
    auth=AUTH,
)
def post_group_step_down(
    request, tribe_id: int, group_id: int, payload: schemas.StepDownIn
):
    group = _group(group_id, tribe_id=tribe_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    return _step_down(request, group.tribe, group, payload)
