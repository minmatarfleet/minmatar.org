"""GET "/groups/{group_id}/requirements" - the group's requirements, for its chiefs (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.requirements.common import (
    load_group,
    requirements_payload,
)
from tribes.endpoints.requirements.schemas import (
    TribeGroupRequirementsResponse,
)

PATH = "/groups/{group_id}/requirements"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "The group's requirements and the staging locations a ship can name (chiefs)",
    "response": {
        200: TribeGroupRequirementsResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def get_group_requirements(request, group_id: int):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    return requirements_payload(group)
