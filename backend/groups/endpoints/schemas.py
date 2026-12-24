"""Schemas and the access check shared by the added characters endpoints."""

from ninja import Schema

from app.errors import ErrorResponse
from groups.helpers.feature_access import FEATURE_DENIED_DETAIL
from groups.helpers.feature_characters import (
    can_manage_characters,
    listed_feature,
)
from groups.models import FeatureCharacter


class FeatureCharacterResponse(Schema):
    character_id: int
    character_name: str


ERRORS = {403: ErrorResponse, 404: ErrorResponse}


def managed_feature(user, code: str):
    """(definition, None), or (None, error response)."""
    definition = listed_feature(code)
    if definition is None:
        return None, (404, ErrorResponse.new("Feature not found."))
    if not can_manage_characters(user, definition):
        return None, (403, ErrorResponse.new(FEATURE_DENIED_DETAIL))
    return definition, None


def added_characters(code: str) -> list[FeatureCharacterResponse]:
    return [
        FeatureCharacterResponse(
            character_id=row.character_id, character_name=row.character_name
        )
        for row in FeatureCharacter.objects.filter(code=code)
    ]
