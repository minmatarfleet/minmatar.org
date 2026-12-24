"""PUT /jump-planner/cyno-pilots/{character_id} - let one be asked, or not."""

from ninja import Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveCharacter
from groups.helpers.feature_access import can_use_feature
from universe.models import CynoPilot
from universe.router import STRUCTURES_FEATURE

router = Router(tags=["Universe"])


class CynoPilotRequest(Schema):
    can_be_asked: bool


@router.put(
    "/cyno-pilots/{int:character_id}",
    summary="Let one of your pilots be asked for cynos, or stop it",
    auth=AuthBearer(),
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
)
def put_cyno_pilot(request, character_id: int, payload: CynoPilotRequest):
    # Anyone may stop being asked, also after they left.
    if payload.can_be_asked and not can_use_feature(
        request.user, STRUCTURES_FEATURE
    ):
        return 403, ErrorResponse(detail="You cannot use the jump planner")
    character = EveCharacter.objects.filter(
        character_id=character_id, user=request.user
    ).first()
    if character is None:
        return 404, ErrorResponse(detail="Character not found")
    if payload.can_be_asked:
        CynoPilot.objects.update_or_create(
            character=character, defaults={"user": request.user}
        )
    else:
        CynoPilot.objects.filter(character=character).delete()
    return 204, None
