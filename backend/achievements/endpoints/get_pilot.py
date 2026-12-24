from ninja import Router

from achievements.endpoints.schemas import PilotAchievements
from achievements.helpers.access import pilot_by_main
from achievements.helpers.profile import pilot_profile
from app.errors import ErrorResponse
from authentication import AuthBearer

router = Router(tags=["Achievements"])


@router.get(
    "/pilots/{int:character_id}",
    response={200: PilotAchievements, 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    summary="A pilot's stamps and positions, by their main character",
)
def get_pilot_achievements(request, character_id: int):
    player, refused = pilot_by_main(request.user, character_id)
    if refused:
        return refused
    return pilot_profile(player.user, player.primary_character)
