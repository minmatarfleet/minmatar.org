"""DELETE /features/{code}/characters/{character_id} - take one off."""

from authentication import AuthBearer
from groups.endpoints.schemas import (
    ERRORS,
    FeatureCharacterResponse,
    added_characters,
    managed_feature,
)
from groups.helpers.feature_characters import remove_character

PATH = "/{code}/characters/{character_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Take a character off a feature's list",
    "auth": AuthBearer(),
    "response": {200: list[FeatureCharacterResponse], **ERRORS},
}


def delete_character(request, code: str, character_id: int):
    definition, error = managed_feature(request.user, code)
    if error:
        return error
    remove_character(definition, character_id, request.user)
    return 200, added_characters(code)
