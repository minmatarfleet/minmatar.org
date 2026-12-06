"""GET "/groups/{group_id}/external-guild" - the group's secondary Discord server (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.group_external_guild.common import load_group, payload
from tribes.endpoints.group_external_guild.schemas import (
    GroupExternalGuildResponse,
)

PATH = "/groups/{group_id}/external-guild"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "The group's secondary Discord server (chiefs see it; the People Team changes it)",
    "response": {
        200: GroupExternalGuildResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def get_group_external_guild(request, group_id: int):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    return payload(request, group)
