"""PATCH /features/{code}/audience - only added pilots, or everyone."""

from typing import Literal

from ninja import Schema

from authentication import AuthBearer
from groups.endpoints.schemas import (
    ERRORS,
    FeatureAudienceResponse,
    audience_response,
    managed_feature,
)
from groups.helpers.feature_audience import set_everyone


class FeatureAudiencePatch(Schema):
    audience: Literal["added", "alliance"]


PATH = "/{code}/audience"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Open a feature to the alliance, or only to added pilots",
    "description": "Applies at once. The list of added pilots is kept.",
    "auth": AuthBearer(),
    "response": {200: FeatureAudienceResponse, **ERRORS},
}


def patch_audience(request, code: str, payload: FeatureAudiencePatch):
    definition, error = managed_feature(request.user, code)
    if error:
        return error
    set_everyone(definition, payload.audience == "alliance", request.user)
    return 200, audience_response(code)
