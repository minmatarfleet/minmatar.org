"""Post tribe step down (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    STEP_DOWN_RESPONSES,
    _step_down,
)
from tribes.models import Tribe

router = Router()


@router.post(
    "/{tribe_id}/chief/step-down",
    summary="Leave the tribe chief seat, and put a member forward for the "
    "executor to appoint.",
    response=STEP_DOWN_RESPONSES,
    auth=AUTH,
)
def post_tribe_step_down(request, tribe_id: int, payload: schemas.StepDownIn):
    tribe = Tribe.objects.filter(pk=tribe_id).first()
    if tribe is None:
        return 404, ErrorResponse(detail="Tribe not found.")
    return _step_down(request, tribe, None, payload)
