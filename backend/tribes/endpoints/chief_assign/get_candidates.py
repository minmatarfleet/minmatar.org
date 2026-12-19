"""GET "/chief-candidates?q=" - find a pilot to make chief.

Structure managers (tribes.structure.manage) search every pilot. With
``tribe_group_id`` the search covers only that group's active members, and
the group's tribe chief and its seated chiefs (who name a successor when they
step down) may use it too. With ``tribe_id`` the search covers the tribe's
members, for the tribe's chief naming a successor.
"""

from typing import List, Optional

from ninja import Router

from authentication import AuthBearer
from eveonline.helpers.characters.characters import user_primary_character
from eveonline.models import EveCharacter
from tribes.helpers.chiefs import can_seat_group_chief
from tribes.helpers.structure import can_manage_structure
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)
from tribes.endpoints.chief_assign.schemas import ChiefCandidateSchema

MIN_QUERY = 2
MAX_RESULTS = 12

PATH = "/chief-candidates"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Find pilots to make chief, by any of their characters' names.",
    "response": {200: List[ChiefCandidateSchema], 403: dict, 404: dict},
    "auth": AuthBearer(),
}

router = Router(tags=["Tribes - Chiefs"])


def get_chief_candidates(
    request,
    q: str = "",
    tribe_group_id: Optional[int] = None,
    tribe_id: Optional[int] = None,
):
    matches = EveCharacter.objects.filter(user__isnull=False)
    if tribe_id is not None and tribe_group_id is None:
        # The tribe's chief names a successor from the tribe's members.
        tribe = Tribe.objects.filter(pk=tribe_id).first()
        if tribe is None:
            return 404, {"detail": "Tribe not found."}
        if not (
            tribe.chief_id == request.user.pk
            or can_manage_structure(request.user)
        ):
            return 403, {"detail": "You can't change chiefs."}
        matches = matches.filter(
            user__tribe_memberships__tribe_group__tribe=tribe,
            user__tribe_memberships__status=(
                TribeGroupMembership.STATUS_ACTIVE
            ),
        )
    elif tribe_group_id is not None:
        tribe_group = (
            TribeGroup.objects.select_related("tribe")
            .filter(pk=tribe_group_id)
            .first()
        )
        if tribe_group is None:
            return 404, {"detail": "TribeGroup not found."}
        if not (
            can_seat_group_chief(request.user, tribe_group)
            # A chief stepping down names a successor from the members.
            or TribeGroupChief.objects.filter(
                tribe_group=tribe_group, user=request.user
            ).exists()
        ):
            return 403, {"detail": "You can't change chiefs."}
        matches = matches.filter(
            user__tribe_memberships__tribe_group=tribe_group,
            user__tribe_memberships__status=(
                TribeGroupMembership.STATUS_ACTIVE
            ),
        )
    elif not can_manage_structure(request.user):
        return 403, {"detail": "You can't change chiefs."}
    q = (q or "").strip()
    if len(q) < MIN_QUERY:
        return 200, []
    matches = (
        matches.filter(character_name__icontains=q)
        .select_related("user")
        .order_by("character_name")[: MAX_RESULTS * 4]
    )
    seen = set()
    results = []
    for character in matches:
        user = character.user
        if user.pk in seen:
            continue
        seen.add(user.pk)
        primary = user_primary_character(user) or character
        results.append(
            {
                "user_id": user.pk,
                "character_id": primary.character_id,
                "character_name": primary.character_name,
                "matched_character_name": (
                    character.character_name
                    if character.character_id != primary.character_id
                    else ""
                ),
            }
        )
        if len(results) >= MAX_RESULTS:
            break
    return 200, results


router.get(PATH, **ROUTE_SPEC)(get_chief_candidates)
