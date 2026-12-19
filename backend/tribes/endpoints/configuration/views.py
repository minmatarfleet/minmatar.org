"""Superuser configuration (tribes.configure) and chief tools for groups."""

from typing import Optional

from django.contrib.auth.models import User
from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.models import AffiliationType
from tribes.endpoints.configuration import schemas
from tribes.endpoints.structure_errors import run
from tribes.helpers import config
from tribes.helpers.chief_regions import clean_region
from tribes.helpers.chief_step_down import step_down
from tribes.helpers.chiefs import ChiefVolunteerError
from tribes.helpers.permissions import user_can_manage_group
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupRank,
    TribeGroupRequirement,
)

router = Router(tags=["Tribes - Configuration"])

AUTH = AuthBearer()
MAX_LOG_PAGE = 100


def _refuse_unless_configure(request):
    if not config.can_configure(request.user):
        return 403, ErrorResponse(detail="Only superusers can do this.")
    return None


def _group(group_id: int, **filters):
    return (
        TribeGroup.objects.select_related("tribe")
        .filter(pk=group_id, **filters)
        .first()
    )


def _config_body(group: TribeGroup) -> dict:
    return {
        "group_id": group.pk,
        "rules": config.group_rules(group),
        "grants": config.group_grants(group),
        "affiliations": [
            {"id": row.pk, "name": row.name}
            for row in AffiliationType.objects.order_by("-priority")
        ],
        "token_types": list(config.TOKEN_TYPES),
    }


@router.get(
    "/groups/{group_id}/config",
    summary="A group's join rules, switches and granted features "
    "(tribes.configure).",
    response={
        200: schemas.GroupConfigSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def get_group_config(request, group_id: int):
    if refused := _refuse_unless_configure(request):
        return refused
    group = _group(group_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    return 200, _config_body(group)


@router.patch(
    "/groups/{group_id}/rules",
    summary="Change a group's join rules and feature switches "
    "(tribes.configure).",
    response={
        200: schemas.GroupRulesSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def patch_group_rules(
    request, group_id: int, payload: schemas.GroupRulesPatch
):
    if refused := _refuse_unless_configure(request):
        return refused
    group = _group(group_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    sent = payload.model_fields_set
    error, rules = run(
        lambda: config.update_group_rules(
            request.user,
            group,
            fields=sent,
            required_token_type=payload.required_token_type,
            require_off_trial=payload.require_off_trial,
            allowed_affiliation_ids=payload.allowed_affiliation_ids,
            toggles={name: getattr(payload, name) for name in config.TOGGLES},
        )
    )
    if error:
        return error
    return 200, rules


@router.put(
    "/groups/{group_id}/grants",
    summary="Give a pilot feature to the group's members, or take it away "
    "(tribes.configure).",
    response={
        200: list[schemas.GrantSchema],
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    auth=AUTH,
)
def put_group_grant(request, group_id: int, payload: schemas.GrantIn):
    if refused := _refuse_unless_configure(request):
        return refused
    group = _group(group_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    error, _ = run(
        lambda: config.set_grant(
            request.user, group, payload.code, payload.granted
        )
    )
    if error:
        return error
    return 200, config.group_grants(group)


def _lock(request, item, payload):
    error, _ = run(lambda: config.set_lock(request.user, item, payload.locked))
    if error:
        return error
    return 200, {"id": item.pk, "locked": payload.locked}


@router.put(
    "/groups/{group_id}/requirements/{requirement_id}/lock",
    summary="Lock or unlock a requirement; chiefs can't change a locked "
    "one (tribes.configure).",
    response={
        200: schemas.LockOut,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def put_requirement_lock(
    request, group_id: int, requirement_id: int, payload: schemas.LockIn
):
    if refused := _refuse_unless_configure(request):
        return refused
    requirement = (
        TribeGroupRequirement.objects.select_related("tribe_group__tribe")
        .filter(pk=requirement_id, tribe_group_id=group_id)
        .first()
    )
    if requirement is None:
        return 404, ErrorResponse(detail="Requirement not found.")
    return _lock(request, requirement, payload)


@router.put(
    "/groups/{group_id}/ranks/{rank_id}/lock",
    summary="Lock or unlock a rank; chiefs can't change a locked one "
    "(tribes.configure).",
    response={
        200: schemas.LockOut,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def put_rank_lock(
    request, group_id: int, rank_id: int, payload: schemas.LockIn
):
    if refused := _refuse_unless_configure(request):
        return refused
    rank = (
        TribeGroupRank.objects.select_related("tribe_group__tribe")
        .filter(pk=rank_id, tribe_group_id=group_id)
        .first()
    )
    if rank is None:
        return 404, ErrorResponse(detail="Rank not found.")
    return _lock(request, rank, payload)


@router.get(
    "/config-log",
    summary="The configuration log, newest first (tribes.configure).",
    response={200: schemas.ConfigLogSchema, 403: ErrorResponse},
    auth=AUTH,
)
def get_config_log(
    request,
    tribe_id: Optional[int] = None,
    group_id: Optional[int] = None,
    limit: int = 50,
    offset: int = 0,
):
    if refused := _refuse_unless_configure(request):
        return refused
    limit = max(1, min(limit, MAX_LOG_PAGE))
    total, rows = config.config_log(
        tribe_id=tribe_id,
        group_id=group_id,
        limit=limit,
        offset=max(0, offset),
    )
    return 200, {
        "total": total,
        "changes": [
            {
                "id": row.pk,
                "created_at": row.created_at,
                "user_name": row.user_name,
                "action": row.action,
                "summary": row.summary,
                "tribe_id": row.tribe_id,
                "tribe_group_id": row.tribe_group_id,
                "before": row.before,
                "after": row.after,
            }
            for row in rows
        ],
    }


def _tribe_settings_body(tribe: Tribe) -> dict:
    guild = tribe.discord_guild
    return {
        "tribe_id": tribe.pk,
        "description": tribe.description,
        "discord_channel_id": tribe.discord_channel_id,
        "discord_guild_id": guild.guild_id if guild else None,
    }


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


@router.patch(
    "/groups/{group_id}/about",
    summary="Edit the group's description and About text (the group's "
    "chiefs).",
    response={
        200: schemas.GroupAboutSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def patch_group_about(
    request, group_id: int, payload: schemas.GroupAboutPatch
):
    group = _group(group_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    if not user_can_manage_group(request.user, group):
        return 403, ErrorResponse(
            detail="Only the group's chiefs can change its About page."
        )
    error, group = run(
        lambda: config.update_group_about(
            request.user,
            group,
            fields=payload.model_fields_set,
            description=payload.description,
            content=payload.content,
        )
    )
    if error:
        return error
    return 200, {
        "group_id": group.pk,
        "description": group.description,
        "content": group.content,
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


@router.post(
    "/{tribe_id}/groups/{group_id}/chief/step-down",
    summary="Leave your chief seat in the group, and put a member forward "
    "for the executor to appoint.",
    response=STEP_DOWN_RESPONSES,
    auth=AUTH,
)
def post_group_step_down(
    request, tribe_id: int, group_id: int, payload: schemas.StepDownIn
):
    group = _group(group_id, tribe_id=tribe_id)
    if group is None:
        return 404, ErrorResponse(detail="Group not found.")
    return _step_down(request, group.tribe, group, payload)


@router.post(
    "/{tribe_id}/chief/step-down",
    summary="Leave the tribe chief seat, and put a member forward for the "
    "executor to appoint.",
    response=STEP_DOWN_RESPONSES,
    auth=AUTH,
)
def post_tribe_step_down(request, tribe_id: int, payload: schemas.StepDownIn):
    tribe = Tribe.objects.filter(pk=tribe_id).first()
    if tribe is None:
        return 404, ErrorResponse(detail="Tribe not found.")
    return _step_down(request, tribe, None, payload)
