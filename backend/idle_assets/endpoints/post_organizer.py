from django.contrib.auth.models import User
from django.db import transaction
from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.models import EvePlayer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.schemas import AssetOrganizerRequest
from idle_assets.helpers.access import denied
from idle_assets.helpers.scopes import record
from idle_assets.models import AssetOrganizer, AssetsRecord

PATH = "/organizers"
ROUTE_SPEC = {
    "response": {
        204: None,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Make a pilot an organizer",
}


def post_organizer(request, payload: AssetOrganizerRequest):
    refused = denied(request.user)
    if refused:
        return refused
    if not request.user.is_superuser:
        return 404, NOT_FOUND
    name = payload.pilot_name.strip()
    player = (
        EvePlayer.objects.filter(
            primary_character__character_name__iexact=name,
            primary_character__alliance_id__in=FL33T_MEMBER_ALLIANCE_IDS,
            user__is_active=True,
        )
        .select_related("primary_character")
        .first()
    )
    if player is None:
        return 400, ErrorResponse(
            detail="No pilot of ours has a main with that name."
        )
    with transaction.atomic():
        _, created = AssetOrganizer.objects.get_or_create(
            user=User.objects.get(pk=player.user_id),
            defaults={"added_by": request.user},
        )
        if created:
            record(
                request.user,
                AssetsRecord.Action.ORGANIZERS,
                f"Added {player.primary_character.character_name}",
            )
    return 204, None
