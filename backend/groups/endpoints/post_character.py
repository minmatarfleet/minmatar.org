"""POST /features/{code}/characters - let a character's owner see a feature."""

from ninja import Field, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.services.coordinators import NotFound
from groups.endpoints.schemas import (
    ERRORS,
    FeatureCharacterResponse,
    added_characters,
    managed_feature,
)
from groups.helpers.feature_characters import add_character


class FeatureCharacterAdd(Schema):
    character_name: str = Field(min_length=1, max_length=255)


PATH = "/{code}/characters"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Let a character's owner, on all their characters, see a feature",
    "description": (
        "By exact name. The character may not be on the site yet: access "
        "starts when its owner signs in with it."
    ),
    "auth": AuthBearer(),
    "response": {
        200: list[FeatureCharacterResponse],
        400: ErrorResponse,
        **ERRORS,
    },
}


def post_character(request, code: str, payload: FeatureCharacterAdd):
    definition, error = managed_feature(request.user, code)
    if error:
        return error
    name = payload.character_name.strip()
    if not name:
        return 400, ErrorResponse.new("Enter a character name.")
    try:
        add_character(definition, name, request.user)
    except NotFound:
        return 400, ErrorResponse.new(f"No character is called {name}.")
    return 200, added_characters(code)
