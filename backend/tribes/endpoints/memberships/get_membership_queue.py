"""The chief's queue: requests, members or former members."""

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.memberships.review_common import GROUP, managed_group
from tribes.endpoints.memberships.review_schemas import MembershipQueueSchema
from tribes.helpers.membership_review import VIEWS, counts, queue

router = Router(tags=["Tribes - Memberships"])


@router.get(
    f"{GROUP}/membership-queue",
    summary="The chief's queue: requests, members or former members.",
    description=(
        "view is requests (oldest first), members (longest-serving first, "
        "with members who no longer meet the requirements flagged) or "
        "inactive (former members). with_counts=true adds the counts of "
        "every view."
    ),
    response={
        200: MembershipQueueSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_membership_queue(
    request,
    tribe_id: int,
    group_id: int,
    view: str = "requests",
    with_counts: bool = False,
):
    group, error = managed_group(request, tribe_id, group_id)
    if error:
        return error
    if view not in VIEWS:
        return 400, ErrorResponse(detail=f"view must be one of {list(VIEWS)}.")
    result = queue(group, view)
    if with_counts:
        result["counts"] = counts(group, {view: result["rows"]})
    return 200, result
