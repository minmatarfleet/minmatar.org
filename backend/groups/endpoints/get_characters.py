"""GET /features/{code}/characters - who can see a feature in testing."""

from authentication import AuthBearer
from groups.endpoints.schemas import (
    ERRORS,
    FeatureCharacterResponse,
    added_characters,
    managed_feature,
)

PATH = "/{code}/characters"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Characters added to a feature, for the people who manage it",
    "auth": AuthBearer(),
    "response": {200: list[FeatureCharacterResponse], **ERRORS},
}


def get_characters(request, code: str):
    _, error = managed_feature(request.user, code)
    if error:
        return error
    return 200, added_characters(code)
