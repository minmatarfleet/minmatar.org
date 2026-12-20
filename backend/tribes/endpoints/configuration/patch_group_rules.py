"""Patch group rules (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    _group,
    _refuse_unless_configure,
)
from tribes.endpoints.structure_errors import run
from tribes.helpers import config

router = Router()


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
