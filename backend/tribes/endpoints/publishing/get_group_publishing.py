"""GET "/groups/{group_id}/publishing" (registered in __init__ with PATCH) - a group's publishing settings."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.publishing.schemas import TribeGroupPublishingSchema
from tribes.endpoints.publishing.serializers import serialize_publishing
from tribes.helpers.permissions import load_managed_group
from tribes.models import TribeGroup

PATH = "/groups/{group_id}/publishing"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Who may publish as the group, and its Discord channel.",
    "description": "Managers of the group only.",
    "response": {
        200: TribeGroupPublishingSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def get_group_publishing(request, group_id: int):
    group, refused = load_managed_group(
        request.user,
        group_id,
        "Only the group's managers can see this.",
        TribeGroup.objects.select_related("tribe", "group__discord_group"),
    )
    if refused:
        return refused
    return 200, serialize_publishing(group, request.user)
