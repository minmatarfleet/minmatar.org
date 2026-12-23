"""Schemas and the access check shared by the "Who can see it" endpoints."""

from typing import Literal

from ninja import Schema

from app.errors import ErrorResponse
from groups.helpers.feature_access import FEATURE_DENIED_DETAIL
from groups.helpers.feature_audience import (
    audience_feature,
    can_manage_audience,
    read_audience,
)


class AudiencePilot(Schema):
    user_id: int
    character_id: int
    character_name: str


class FeatureAudienceResponse(Schema):
    code: str
    # "added": only the pilots on the list; "alliance": everyone in it.
    audience: Literal["added", "alliance"]
    # Kept, and still returned, while the audience is "alliance".
    pilots: list[AudiencePilot]


ERRORS = {403: ErrorResponse, 404: ErrorResponse}


def managed_feature(user, code: str):
    """(definition, None), or (None, error response)."""
    definition = audience_feature(code)
    if definition is None:
        return None, (404, ErrorResponse.new("Feature not found."))
    if not can_manage_audience(user, definition):
        return None, (403, ErrorResponse.new(FEATURE_DENIED_DETAIL))
    return definition, None


def audience_response(code: str) -> FeatureAudienceResponse:
    setting = read_audience(code)
    return FeatureAudienceResponse(
        code=code,
        audience="alliance" if setting["everyone"] else "added",
        pilots=setting["pilots"],
    )
