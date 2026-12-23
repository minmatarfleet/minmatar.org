"""POST /features/{code}/audience/pilots - let a pilot see a feature."""

from ninja import Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.endpoints.schemas import (
    ERRORS,
    FeatureAudienceResponse,
    audience_response,
    managed_feature,
)
from groups.helpers.feature_audience import NotInAudience, add_pilot


class AudiencePilotAdd(Schema):
    user_id: int


PATH = "/{code}/audience/pilots"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Let a pilot, on all their characters, see a feature",
    "auth": AuthBearer(),
    "response": {200: FeatureAudienceResponse, 400: ErrorResponse, **ERRORS},
}


def post_audience_pilot(request, code: str, payload: AudiencePilotAdd):
    definition, error = managed_feature(request.user, code)
    if error:
        return error
    try:
        add_pilot(definition, payload.user_id, request.user)
    except NotInAudience:
        return 400, ErrorResponse.new("Only alliance pilots can be added.")
    return 200, audience_response(code)
