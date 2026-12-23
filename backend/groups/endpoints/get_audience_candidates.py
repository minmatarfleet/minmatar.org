"""GET /features/{code}/audience/candidates?q= - find a pilot to add."""

from authentication import AuthBearer
from groups.endpoints.schemas import ERRORS, AudiencePilot, managed_feature
from groups.helpers.feature_audience import find_pilots

PATH = "/{code}/audience/candidates"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Alliance pilots who can still be added to a feature",
    "auth": AuthBearer(),
    "response": {200: list[AudiencePilot], **ERRORS},
}


def get_audience_candidates(request, code: str, q: str = ""):
    _, error = managed_feature(request.user, code)
    if error:
        return error
    return 200, find_pilots(code, q)
