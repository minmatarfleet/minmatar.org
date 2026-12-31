"""GET "/{tribe_id}/groups/{group_id}/invitations/candidates" - pilot search."""

from typing import List

from ninja import Router

from authentication import AuthBearer
from eveonline.helpers.characters.characters import (
    main_characters_only,
    user_primary_character,
)
from eveonline.models import EveCharacter
from tribes.endpoints.invitations.schemas import InvitationCandidateSchema
from tribes.endpoints.invitations.serializers import corporation_names
from tribes.helpers import user_can_manage_group
from tribes.helpers.invitations import blocker_fields, invite_blocker
from tribes.models import TribeGroup

MIN_QUERY = 2
MAX_RESULTS = 12

PATH = "/{tribe_id}/groups/{group_id}/invitations/candidates"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Find pilots to invite, by their main character's name.",
    "response": {
        200: List[InvitationCandidateSchema],
        403: dict,
        404: dict,
    },
    "auth": AuthBearer(),
}

router = Router(tags=["Tribes - Invitations"])


def get_invitation_candidates(
    request, tribe_id: int, group_id: int, q: str = ""
):
    tg = TribeGroup.objects.filter(pk=group_id, tribe_id=tribe_id).first()
    if not tg:
        return 404, {"detail": "TribeGroup not found."}
    if not user_can_manage_group(request.user, tg):
        return 403, {"detail": "Only people who manage this group can invite."}

    q = (q or "").strip()
    if len(q) < MIN_QUERY:
        return 200, []

    matches = (
        main_characters_only(
            EveCharacter.objects.filter(
                character_name__icontains=q, user__isnull=False
            )
        )
        .select_related("user")
        .order_by("character_name")[: MAX_RESULTS * 4]
    )
    pilots = {}
    for character in matches:
        user = character.user
        if user.pk not in pilots:
            pilots[user.pk] = user_primary_character(user) or character
        if len(pilots) >= MAX_RESULTS:
            break
    corp_names = corporation_names(pilots.values())
    users = {character.user_id: character.user for character in matches}
    results = [
        {
            "user_id": user_id,
            "character_id": primary.character_id,
            "character_name": primary.character_name,
            "corporation_id": primary.corporation_id,
            "corporation_name": corp_names.get(primary.corporation_id),
            "matched_character_name": "",
            **blocker_fields(invite_blocker(users[user_id], tg)),
        }
        for user_id, primary in pilots.items()
    ]
    return 200, results


router.get(PATH, **ROUTE_SPEC)(get_invitation_candidates)
