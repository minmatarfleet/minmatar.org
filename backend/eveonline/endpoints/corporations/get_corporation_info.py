"""GET /corporations/{corporation_id}/info - get a corporation's info."""

from eveuniverse.models import EveFaction
from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthLenient
from eveonline.endpoints.corporations.schemas import CorporationInfoResponse
from eveonline.helpers.corporations.prime_timezones import prime_timezones
from eveonline.helpers.corporations.profile import (
    load_corporation,
    public_profile,
    split_requirements,
    split_timezones,
)
from eveonline.models import EveAlliance

router = Router(tags=["Corporations"])


@router.get(
    "corporations/{corporation_id}/info",
    response={200: CorporationInfoResponse, 404: ErrorResponse},
    auth=AuthLenient(),
    summary="Get a corporation's public profile",
)
def get_corporation_info(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, {"detail": "Corporation not found"}
    response = {
        "corporation_id": corporation.corporation_id,
        "corporation_name": corporation.name,
        "tagline": corporation.tagline,
        "introduction": corporation.introduction,
        "biography": corporation.biography,
        "timezones": split_timezones(corporation.timezones),
        "prime_timezones": prime_timezones([corporation])[corporation_id],
        "requirements": split_requirements(corporation.requirements),
        "type": corporation.type,
        "active": corporation.active,
        "trial": corporation.trial,
        **public_profile(corporation, request.user),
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
    return response
