"""POST "/groups/{group_id}/requirements" - add a requirement (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.requirements.common import (
    inputs,
    load_group,
    requirements_payload,
)
from tribes.endpoints.requirements.schemas import (
    RequirementIn,
    TribeGroupRequirementsResponse,
)
from tribes.endpoints.structure_errors import run
from tribes.helpers.requirement_edit import add_requirement

PATH = "/groups/{group_id}/requirements"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add a requirement to the group (chiefs)",
    "response": {
        200: TribeGroupRequirementsResponse,
        400: ErrorResponse,
        502: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def post_group_requirement(request, group_id: int, payload: RequirementIn):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    error, _ = run(
        lambda: add_requirement(group, *inputs(payload), request.user)
    )
    if error:
        return error
    return requirements_payload(group)
