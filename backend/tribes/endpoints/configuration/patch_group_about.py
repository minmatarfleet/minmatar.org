"""Patch group about (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    _group,
)
from tribes.endpoints.structure_errors import run
from tribes.helpers import config
from tribes.helpers.permissions import user_can_manage_group

router = Router()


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
