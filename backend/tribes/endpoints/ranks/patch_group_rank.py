"""PATCH "/groups/{group_id}/ranks/{rank_id}" - rename, reorder, or change a rank's Discord role (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.ranks.common import load_group, ranks_payload
from tribes.endpoints.ranks.schemas import TribeGroupRanksResponse
from tribes.endpoints.ranks.schemas import RankPatch
from tribes.helpers.rank_edit import RankError, update_rank
from tribes.helpers.structure import StructureError

PATH = "/groups/{group_id}/ranks/{rank_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Rename or reorder a rank (chiefs), or change its Discord role (People Team)",
    "response": {
        200: TribeGroupRanksResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def patch_group_rank(request, group_id: int, rank_id: int, payload: RankPatch):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    rank = group.ranks.filter(pk=rank_id).first()
    if rank is None:
        return 404, {"detail": "Rank not found."}
    try:
        update_rank(
            request.user,
            rank,
            name=payload.name,
            sort_order=payload.sort_order,
            discord_role=payload.discord_role,
        )
    except (RankError, StructureError) as exc:
        return exc.status_code, {"detail": str(exc)}
    return ranks_payload(request, group)
