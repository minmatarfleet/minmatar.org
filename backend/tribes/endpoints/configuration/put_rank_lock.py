"""Put rank lock (tribe configuration)."""

from ninja import Router

from app.errors import ErrorResponse
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    _lock,
    _refuse_unless_configure,
)
from tribes.models import TribeGroupRank

router = Router()


@router.put(
    "/groups/{group_id}/ranks/{rank_id}/lock",
    summary="Lock or unlock a rank; chiefs can't change a locked one "
    "(tribes.configure).",
    response={
        200: schemas.LockOut,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AUTH,
)
def put_rank_lock(
    request, group_id: int, rank_id: int, payload: schemas.LockIn
):
    if refused := _refuse_unless_configure(request):
        return refused
    rank = (
        TribeGroupRank.objects.select_related("tribe_group__tribe")
        .filter(pk=rank_id, tribe_group_id=group_id)
        .first()
    )
    if rank is None:
        return 404, ErrorResponse(detail="Rank not found.")
    return _lock(request, rank, payload)
