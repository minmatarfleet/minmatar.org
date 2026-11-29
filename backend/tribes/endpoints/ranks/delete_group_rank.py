"""DELETE "/groups/{group_id}/ranks/{rank_id}" - remove a rank (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.ranks.common import load_group, ranks_payload
from tribes.endpoints.ranks.schemas import TribeGroupRanksResponse
from tribes.helpers.rank_edit import remove_rank

PATH = "/groups/{group_id}/ranks/{rank_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Remove a rank: holders keep their membership without it (chiefs)",
    "response": {
        200: TribeGroupRanksResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def delete_group_rank(request, group_id: int, rank_id: int):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    rank = group.ranks.filter(pk=rank_id).first()
    if rank is None:
        return 404, {"detail": "Rank not found."}
    remove_rank(rank)
    return ranks_payload(request, group)
