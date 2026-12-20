"""Patch tribe settings (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    _refuse_unless_configure,
    _tribe_settings_body,
)
from tribes.endpoints.structure_errors import run
from tribes.helpers import config
from tribes.models import Tribe

router = Router()


@router.patch(
    "/{tribe_id}/settings",
    summary="Change a tribe's description and Discord channel or server "
    "(tribes.configure).",
    response={
        200: schemas.TribeSettingsSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def patch_tribe_settings(
    request, tribe_id: int, payload: schemas.TribeSettingsPatch
):
    if refused := _refuse_unless_configure(request):
        return refused
    tribe = (
        Tribe.objects.select_related("discord_guild")
        .filter(pk=tribe_id)
        .first()
    )
    if tribe is None:
        return 404, ErrorResponse(detail="Tribe not found.")
    error, tribe = run(
        lambda: config.update_tribe_details(
            request.user,
            tribe,
            fields=payload.model_fields_set,
            description=payload.description,
            discord_channel_id=payload.discord_channel_id,
            discord_guild_id=payload.discord_guild_id,
        )
    )
    if error:
        return error
    return 200, _tribe_settings_body(tribe)
