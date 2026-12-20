"""One pilot's review pane: why they qualify, who they are, earlier decisions."""

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.memberships.review_common import GROUP, managed_group
from tribes.endpoints.memberships.review_schemas import MembershipReviewSchema
from tribes.helpers.membership_review import review
from tribes.models import TribeGroupMembership

router = Router(tags=["Tribes - Memberships"])


@router.get(
    f"{GROUP}/memberships/{{membership_id}}/review",
    summary="Why a pilot qualifies, who they are, and earlier decisions.",
    description=(
        "Each required hull on the account with its location, each required "
        "skill per applied character, the account's characters, activity "
        "against their corp over 90 days, their trial (requests) or their "
        "activity in the group (members), and their history in the group."
    ),
    response={
        200: MembershipReviewSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_membership_review(
    request, tribe_id: int, group_id: int, membership_id: int
):
    group, error = managed_group(request, tribe_id, group_id)
    if error:
        return error
    membership = (
        TribeGroupMembership.objects.filter(
            pk=membership_id, tribe_group=group
        )
        .select_related("user", "tribe_group")
        .prefetch_related("characters__character")
        .first()
    )
    if membership is None:
        return 404, ErrorResponse(detail="Membership not found.")
    return 200, review(membership)
