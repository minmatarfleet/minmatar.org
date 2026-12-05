"""PUT "/groups/{group_id}/external-guild" - bind the group to a server, or change the binding (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.group_external_guild.common import load_group, payload
from tribes.endpoints.group_external_guild.schemas import (
    ExternalGuildBindingIn,
    GroupExternalGuildResponse,
)
from tribes.endpoints.structure_errors import run
from tribes.helpers.external_guild_edit import save_binding

PATH = "/groups/{group_id}/external-guild"
METHOD = "put"
ROUTE_SPEC = {
    "summary": "Bind the group to a secondary Discord server, or change it (People Team)",
    "response": {
        200: GroupExternalGuildResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        502: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def _snowflake(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def put_group_external_guild(
    request, group_id: int, payload_in: ExternalGuildBindingIn
):
    group, refused = load_group(request, group_id, edit=True)
    if refused:
        return refused
    guild_id = _snowflake(payload_in.guild_id)
    role_id = _snowflake(payload_in.member_role_id)
    if not guild_id or not role_id:
        return 400, {"detail": "Pick a server and a role."}
    error, _ = run(
        lambda: save_binding(
            request.user,
            group,
            guild_id=guild_id,
            member_role_id=role_id,
            alert_channel_id=_snowflake(payload_in.alert_channel_id),
            is_active=payload_in.is_active,
        )
    )
    if error:
        return error
    return payload(request, group)
