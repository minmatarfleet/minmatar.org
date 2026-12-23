"""GET /features/{code}/audience - who can see a feature."""

from authentication import AuthBearer
from groups.endpoints.schemas import (
    ERRORS,
    FeatureAudienceResponse,
    audience_response,
    managed_feature,
)

PATH = "/{code}/audience"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Who can see a feature, for the people who manage it",
    "auth": AuthBearer(),
    "response": {200: FeatureAudienceResponse, **ERRORS},
}


def get_audience(request, code: str):
    _, error = managed_feature(request.user, code)
    if error:
        return error
    return 200, audience_response(code)
