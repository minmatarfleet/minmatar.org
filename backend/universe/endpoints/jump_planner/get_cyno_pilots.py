"""GET /jump-planner/cyno-pilots - which of your pilots can be asked."""

from typing import List

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveCharacter, EveCharacterSkill
from groups.helpers.feature_access import can_use_feature
from universe.endpoints.jump_planner.schemas import JumpCynoPilot
from universe.jump.cynos import CYNOSURAL_FIELD_THEORY, cyno_ships
from universe.jump.starmap import StarMapMissing, star_map
from universe.models import CynoPilot
from universe.router import STRUCTURES_FEATURE

router = Router(tags=["Universe"])


@router.get(
    "/cyno-pilots",
    summary="Your pilots who can light a cyno, and who may be asked",
    auth=AuthBearer(),
    response={
        200: List[JumpCynoPilot],
        403: ErrorResponse,
        503: ErrorResponse,
    },
)
def get_cyno_pilots(request):
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot use the jump planner")
    try:
        universe = star_map()
    except StarMapMissing as error:
        return 503, ErrorResponse.log("The star map is missing", error)
    trained = EveCharacterSkill.objects.filter(
        character__user=request.user,
        skill_id=CYNOSURAL_FIELD_THEORY,
        skill_level__gte=1,
    ).values_list("character_id", flat=True)
    characters = list(
        EveCharacter.objects.filter(
            user=request.user, pk__in=list(trained)
        ).order_by("character_name")
    )
    ids = [character.pk for character in characters]
    asked = set(
        CynoPilot.objects.filter(
            character_id__in=ids, user=request.user
        ).values_list("character_id", flat=True)
    )
    places = {}
    for ship in cyno_ships(ids, None, universe):
        name = universe.systems[ship.system_id].name
        rows = places.setdefault(ship.character_id, [])
        if (ship.ship_name, name) not in rows:
            rows.append((ship.ship_name, name))
    return [
        JumpCynoPilot(
            character_id=character.character_id,
            character_name=character.character_name,
            can_be_asked=character.pk in asked,
            ships=[
                {"ship_name": ship, "system_name": system}
                for ship, system in places.get(character.character_id, [])
            ],
        )
        for character in characters
    ]
