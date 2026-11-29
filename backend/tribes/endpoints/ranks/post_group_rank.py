"""POST "/groups/{group_id}/ranks" - add a rank (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.ranks.common import load_group, ranks_payload
from tribes.endpoints.ranks.schemas import TribeGroupRanksResponse
from tribes.endpoints.ranks.schemas import RankIn
from tribes.helpers.rank_edit import RankError, add_rank
from tribes.helpers.structure import StructureError

PATH = "/groups/{group_id}/ranks"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add a rank (chiefs; a Discord role needs the People Team)",
    "response": {
        200: TribeGroupRanksResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def post_group_rank(request, group_id: int, payload: RankIn):
    group, refused = load_group(request, group_id)
    if refused:
        return refused
    try:
        add_rank(
            request.user,
            group,
            name=payload.name,
            code=payload.code,
            sort_order=payload.sort_order,
            discord_role=payload.discord_role,
        )
    except (RankError, StructureError) as exc:
        return exc.status_code, {"detail": str(exc)}
    return ranks_payload(request, group)
