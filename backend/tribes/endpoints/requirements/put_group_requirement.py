"""PUT "/groups/{group_id}/requirements/{requirement_id}" - replace a requirement (#3001)."""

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
from tribes.helpers.requirement_edit import (
    RequirementError,
    replace_requirement,
)

PATH = "/groups/{group_id}/requirements/{requirement_id}"
METHOD = "put"
ROUTE_SPEC = {
    "summary": "Replace a requirement's skills and ships (chiefs)",
    "response": {
        200: TribeGroupRequirementsResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def put_group_requirement(
    request, group_id: int, requirement_id: int, payload: RequirementIn
):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    requirement = group.requirements.filter(pk=requirement_id).first()
    if requirement is None:
        return 404, {"detail": "Requirement not found."}
    try:
        replace_requirement(requirement, *inputs(payload))
    except RequirementError as exc:
        return exc.status_code, {"detail": str(exc)}
    return requirements_payload(group)
