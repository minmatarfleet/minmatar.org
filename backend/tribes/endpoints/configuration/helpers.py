"""Shared helpers for the superuser configuration, the configuration log and chief tools."""

from django.contrib.auth.models import User

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.models import AffiliationType
from tribes.endpoints.configuration import schemas
from tribes.endpoints.structure_errors import run
from tribes.helpers import config
from tribes.helpers.chief_regions import clean_region
from tribes.helpers.chief_step_down import step_down
from tribes.helpers.chiefs import ChiefVolunteerError
from tribes.models import Tribe, TribeGroup

AUTH = AuthBearer()
MAX_LOG_PAGE = 100


def _refuse_unless_configure(request):
    if not config.can_configure(request.user):
        return 403, ErrorResponse(detail=config.CONFIGURE_REFUSED)
    return None


def _group(group_id: int, **filters):
    return (
        TribeGroup.objects.select_related("tribe")
        .filter(pk=group_id, **filters)
        .first()
    )


def _config_body(group: TribeGroup, user) -> dict:
    return {
        "group_id": group.pk,
        "rules": config.group_rules(group),
        "grants": config.group_grants(group),
        "can_grant": config.can_grant(user),
        "affiliations": [
            {"id": row.pk, "name": row.name}
            for row in AffiliationType.objects.order_by("-priority")
        ],
        "token_types": list(config.TOKEN_TYPES),
    }


def _lock(request, item, payload):
    error, _ = run(lambda: config.set_lock(request.user, item, payload.locked))
    if error:
        return error
    return 200, {"id": item.pk, "locked": payload.locked}


def _tribe_settings_body(tribe: Tribe) -> dict:
    guild = tribe.discord_guild
    return {
        "tribe_id": tribe.pk,
        "description": tribe.description,
        "discord_channel_id": tribe.discord_channel_id,
        "discord_guild_id": guild.guild_id if guild else None,
    }


def _step_down(request, tribe: Tribe, group, payload):
    successor = None
    if payload.successor_user_id is not None:
        successor = User.objects.filter(
            pk=payload.successor_user_id, is_active=True
        ).first()
        if successor is None:
            return 404, ErrorResponse(detail="Pilot not found.")
    region = None
    if payload.region:
        region = clean_region(payload.region)
        if region is None:
            return 400, ErrorResponse(detail="Pick the US or EU seat.")
    try:
        offer = step_down(
            request.user, tribe, group, successor=successor, region=region
        )
    except ChiefVolunteerError as exc:
        return exc.status_code, ErrorResponse(detail=str(exc))
    return 200, {
        "stepped_down": True,
        "nominated_user_id": offer.user_id if offer else None,
    }


STEP_DOWN_RESPONSES = {
    200: schemas.StepDownOut,
    400: ErrorResponse,
    403: ErrorResponse,
    404: ErrorResponse,
    503: ErrorResponse,
}
