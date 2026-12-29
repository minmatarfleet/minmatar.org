"""GET /corporations/{corporation_id} - get a corporation by ID."""

from eveuniverse.models import EveFaction
from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import CorporationResponse
from eveonline.helpers.characters.identity import primary_characters_for_users
from eveonline.helpers.corporations.permissions import (
    can_manage_corporation,
    can_view_alt_links,
    can_view_corporation_members,
)
from eveonline.helpers.corporations.prime_timezones import prime_timezones
from eveonline.helpers.corporations.profile import (
    load_corporation,
    public_profile,
    split_requirements,
    split_timezones,
)
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from groups.helpers.feature_access import is_community_member

router = Router(tags=["Corporations"])


@router.get(
    "corporations/{corporation_id}",
    response={200: CorporationResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    summary="Get a corporation by ID",
)
def get_corporation_by_id(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    response = {
        "corporation_id": corporation.corporation_id,
        "corporation_name": corporation.name,
        "tagline": corporation.tagline,
        "introduction": corporation.introduction,
        "biography": corporation.biography,
        # Leadership guidance, the same audience as the admin endpoint.
        "executor_notes": (
            corporation.executor_notes
            if can_manage_corporation(request.user, corporation)
            else None
        ),
        "timezones": split_timezones(corporation.timezones),
        "prime_timezones": prime_timezones([corporation])[corporation_id],
        "requirements": split_requirements(corporation.requirements),
        "type": corporation.type,
        "active": corporation.active,
        "trial": corporation.trial,
        **public_profile(corporation, request.user),
        "directors": [
            {
                "character_id": c.character_id,
                "character_name": c.character_name,
            }
            for c in corporation.directors.all()
        ],
        "recruiters": [
            {
                "character_id": c.character_id,
                "character_name": c.character_name,
            }
            for c in corporation.recruiters.all()
        ],
        "stewards": [
            {
                "character_id": c.character_id,
                "character_name": c.character_name,
            }
            for c in corporation.stewards.all()
        ],
    }
    if (
        corporation.alliance
        and EveAlliance.objects.filter(
            alliance_id=corporation.alliance.alliance_id
        ).exists()
    ):
        alliance = EveAlliance.objects.get(
            alliance_id=corporation.alliance.alliance_id
        )
        response["alliance_id"] = alliance.alliance_id
        response["alliance_name"] = alliance.name
    if (
        corporation.faction
        and EveFaction.objects.filter(id=corporation.faction_id).exists()
    ):
        faction = EveFaction.objects.get(id=corporation.faction_id)
        response["faction_id"] = faction.id
        response["faction_name"] = faction.name
    response["members"] = _roster(request.user, corporation)
    return response


def _roster(user, corporation: EveCorporation) -> list[dict]:
    """The corporation's characters, for community members and whoever sees its
    Members tab. Who signed up on
    the site, and which alt is whose, is for its leadership, its recruiters
    and holders of the alliance-wide member lists."""
    show_mains = can_view_alt_links(user, corporation)
    show_sign_up = show_mains or can_view_corporation_members(
        user, corporation
    )
    if not show_sign_up and not is_community_member(user):
        return []
    characters = EveCharacter.objects.filter(
        corporation_id=corporation.corporation_id
    )
    if show_sign_up:
        characters = characters.select_related("token")
    mains = (
        primary_characters_for_users(
            character.user_id for character in characters if character.token
        )
        if show_mains
        else {}
    )
    rows = []
    for character in characters:
        payload = {
            "character_id": character.character_id,
            "character_name": character.character_name,
        }
        rows.append(payload)
        if not show_sign_up:
            continue
        if character.exempt:
            payload["exempt"] = True
        if character.token:
            payload["registered"] = True
        if character.token and show_mains:
            primary_character = mains.get(character.user_id)
            if (
                primary_character
                and primary_character.character_id != character.character_id
            ):
                payload["primary_character_id"] = (
                    primary_character.character_id
                )
                payload["primary_character_name"] = (
                    primary_character.character_name
                )
    return rows
