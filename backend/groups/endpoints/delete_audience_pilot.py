"""DELETE /features/{code}/audience/pilots/{user_id} - take a pilot off."""

from authentication import AuthBearer
from groups.endpoints.schemas import (
    ERRORS,
    FeatureAudienceResponse,
    audience_response,
    managed_feature,
)
from groups.helpers.feature_audience import remove_pilot

PATH = "/{code}/audience/pilots/{user_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Take a pilot off a feature's list",
    "auth": AuthBearer(),
    "response": {200: FeatureAudienceResponse, **ERRORS},
}


def delete_audience_pilot(request, code: str, user_id: int):
    definition, error = managed_feature(request.user, code)
    if error:
        return error
    remove_pilot(definition, user_id, request.user)
    return 200, audience_response(code)
