"""Chief review: the queue, one pilot's review pane, the audit log."""

from typing import List

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.memberships.review_schemas import (
    AuditEventSchema,
    MembershipQueueSchema,
    MembershipReviewSchema,
)
from tribes.helpers import user_can_manage_group
from tribes.helpers.membership_review import (
    VIEWS,
    audit_log,
    counts,
    queue,
    review,
)
from tribes.models import TribeGroup, TribeGroupMembership

router = Router(tags=["Tribes - Memberships"])

GROUP = "/{tribe_id}/groups/{group_id}"


def _managed_group(request, tribe_id: int, group_id: int):
    group = TribeGroup.objects.filter(pk=group_id, tribe_id=tribe_id).first()
    if group is None:
        return None, (404, ErrorResponse(detail="TribeGroup not found."))
    if not user_can_manage_group(request.user, group):
        return None, (
            403,
            ErrorResponse(detail="Only the group's chiefs can review."),
        )
    return group, None


@router.get(
    f"{GROUP}/membership-queue",
    summary="The chief's queue: requests, members or former members.",
    description=(
        "view is requests (oldest first), members (longest-serving first, "
        "with members who no longer meet the requirements flagged) or "
        "inactive (former members). Counts cover every view."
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
    request, tribe_id: int, group_id: int, view: str = "requests"
):
    group, error = _managed_group(request, tribe_id, group_id)
    if error:
        return error
    if view not in VIEWS:
        return 400, ErrorResponse(detail=f"view must be one of {list(VIEWS)}.")
    return 200, {**queue(group, view), "counts": counts(group)}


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
    group, error = _managed_group(request, tribe_id, group_id)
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


@router.get(
    f"{GROUP}/membership-audit",
    summary="Every membership change in the group, newest first.",
    response={
        200: List[AuditEventSchema],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_membership_audit(request, tribe_id: int, group_id: int):
    group, error = _managed_group(request, tribe_id, group_id)
    if error:
        return error
    return 200, audit_log(group)
