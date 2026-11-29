"""POST "/groups/{group_id}/requirements" - add a requirement (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.requirements.common import (
    load_group,
    requirements_payload,
)
from tribes.endpoints.requirements.schemas import (
    TribeGroupRequirementsResponse,
)
from tribes.endpoints.requirements.common import inputs
from tribes.endpoints.requirements.schemas import RequirementIn
from tribes.helpers.requirement_edit import RequirementError, add_requirement

PATH = "/groups/{group_id}/requirements"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add a requirement to the group (chiefs)",
    "response": {
        200: TribeGroupRequirementsResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def post_group_requirement(request, group_id: int, payload: RequirementIn):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    try:
        add_requirement(group, *inputs(payload))
    except RequirementError as exc:
        return exc.status_code, {"detail": str(exc)}
    return requirements_payload(group)
