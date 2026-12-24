from ninja import Router

from achievements.endpoints.schemas import PilotAchievements
from achievements.helpers.profile import pilot_profile
from authentication import AuthBearer
from eveonline.helpers.characters.identity import primary_character_for_user

router = Router(tags=["Achievements"])


@router.get(
    "/me",
    response=PilotAchievements,
    auth=AuthBearer(),
    summary="Your own stamps and positions",
)
def get_my_achievements(request):
    return pilot_profile(
        request.user, primary_character_for_user(request.user)
    )
