"""DELETE "/groups/{group_id}/requirements/{requirement_id}" - remove a requirement (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.requirements.common import (
    load_group,
    requirements_payload,
)
from tribes.endpoints.requirements.schemas import (
    TribeGroupRequirementsResponse,
)
from tribes.endpoints.structure_errors import run
from tribes.helpers.requirement_edit import remove_requirement

PATH = "/groups/{group_id}/requirements/{requirement_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Remove a requirement (chiefs)",
    "response": {
        200: TribeGroupRequirementsResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def delete_group_requirement(request, group_id: int, requirement_id: int):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    requirement = group.requirements.filter(pk=requirement_id).first()
    if requirement is None:
        return 404, {"detail": "Requirement not found."}
    error, _ = run(lambda: remove_requirement(requirement, request.user))
    if error:
        return error
    return requirements_payload(group)
