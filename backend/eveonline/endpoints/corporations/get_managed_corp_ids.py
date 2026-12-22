"""GET /managed - get IDs of corporations the current user can manage."""

from typing import List

from ninja import Router

from authentication import AuthBearer
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.corporations.permissions import can_manage_corporation

router = Router(tags=["Corporations"])


@router.get(
    "managed",
    response=List[int],
    auth=AuthBearer(),
    summary="Get IDs of corporations the current user can manage",
)
def get_managed_corp_ids(request) -> List[int]:
    user = request.user
    corporations = (
        member_corporations()
        .select_related("alliance", "ceo", "ceo__token")
        .prefetch_related("directors__token")
    )
    return sorted(
        corp.corporation_id
        for corp in corporations
        if can_manage_corporation(user, corp)
    )
