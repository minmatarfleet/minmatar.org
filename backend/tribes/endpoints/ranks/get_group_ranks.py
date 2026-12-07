"""GET "/groups/{group_id}/ranks" - the group's ranks, for its chiefs (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.ranks.common import load_group, ranks_payload
from tribes.endpoints.ranks.schemas import TribeGroupRanksResponse

PATH = "/groups/{group_id}/ranks"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "The group's ranks, their Discord roles and holders (chiefs)",
    "response": {
        200: TribeGroupRanksResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def get_group_ranks(request, group_id: int):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    return ranks_payload(request, group)
