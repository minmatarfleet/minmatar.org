"""POST /{fleet_id}/tracking — start in-game tracking and Discord ping."""

import logging

from typing import Optional

from app.errors import ErrorResponse
from authentication import AuthBearer

from eveonline.helpers.characters import user_characters
from fleets.endpoints.schemas import StartFleetRequest
from fleets.helpers.fc_rights import is_fleet_fc
from fleets.helpers.fleet_boss import ESI_UNANSWERED, NO_BOSS
from fleets.models import EveFleet

logger = logging.getLogger(__name__)

PATH = "/{fleet_id}/tracking"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: None, 403: ErrorResponse, 400: ErrorResponse},
    "description": (
        "Start a fleet and send a discord ping, must be the owner of the "
        "fleet. Without fc_character_id, uses the owner's main, or else "
        "whichever of their characters is fleet boss in game."
    ),
}


def start_fleet(
    request, fleet_id: int, payload: Optional[StartFleetRequest] = None
):
    fleet = EveFleet.objects.get(id=fleet_id)
    if not is_fleet_fc(request.user, fleet):
        return 403, ErrorResponse.warn(
            "Not authorized to start this fleet",
            f"User {request.user.username} does not have permission to start tracking fleet {fleet_id}",
        )
    fc_character_id = (payload.fc_character_id if payload else None) or None
    if (
        fc_character_id is not None
        and not user_characters(request.user)
        .filter(character_id=fc_character_id)
        .exists()
    ):
        return 403, ErrorResponse(
            detail="Character not found or not one of your characters"
        )
    try:
        fleet.start(fc_character_id)
    except Exception as e:
        if NO_BOSS in str(e) or ESI_UNANSWERED in str(e):
            return 400, ErrorResponse.warn(str(e), e)
        if "not in a fleet" in str(e):
            return 400, ErrorResponse.warn("Not currently in a fleet", e)
        if "not the fleet commander" in str(e):
            return 400, ErrorResponse.warn(
                "Must be the fleet commander of your in-game fleet", e
            )
        else:
            return 400, ErrorResponse.warn(
                f"Error starting fleet {fleet.id}", e
            )

    logger.info("Fleet %d started by %s", fleet.id, request.user.username)
    return 200, None
