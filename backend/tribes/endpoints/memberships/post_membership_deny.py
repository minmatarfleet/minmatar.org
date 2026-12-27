"""POST "/{tribe_id}/groups/{group_id}/memberships/{membership_id}/deny"."""

from django.db import transaction
from ninja import Router

from authentication import AuthBearer
from tribes.endpoints.memberships.schemas import (
    DenyMembershipRequest,
    MembershipSchema,
    body_spec,
    optional_body,
)
from tribes.endpoints.memberships.serializers import serialize_membership
from tribes.helpers import user_can_manage_group
from tribes.helpers.membership_decisions import (
    decline_fields,
    locked_membership,
    notify_declined,
)
from tribes.models import TribeGroup, TribeGroupMembership

PATH = "/{tribe_id}/groups/{group_id}/memberships/{membership_id}/deny"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Deny a pending membership (chief only).",
    "description": (
        "Takes a reason, a message and a wait in days before the pilot may "
        "apply again, and DMs the pilot all three."
    ),
    "response": {200: MembershipSchema, 400: dict, 403: dict, 404: dict},
    "auth": AuthBearer(),
    "openapi_extra": body_spec(DenyMembershipRequest),
}

router = Router(tags=["Tribes - Memberships"])


def _deny(request, tg, membership_id: int):
    """``(membership, None)`` once declined, else ``(None, error response)``.
    Call inside atomic(): the row stays locked until the decline is saved."""
    membership = locked_membership(tg, membership_id)
    if not membership:
        return None, (404, {"detail": "Membership not found."})
    if membership.status != TribeGroupMembership.STATUS_PENDING:
        return None, (
            400,
            {
                "detail": f"Cannot deny a membership with status '{membership.status}'."
            },
        )

    payload, error = optional_body(request, DenyMembershipRequest)
    if error:
        return None, (400, {"detail": error})
    error = decline_fields(
        membership,
        reason=payload.reason,
        message=payload.message,
        cooldown_days=payload.cooldown_days,
    )
    if error:
        return None, (400, {"detail": error})

    membership.status = TribeGroupMembership.STATUS_INACTIVE
    membership.history_inactive_reason = "denied"
    membership.history_changed_by = request.user
    membership.save()
    return membership, None


def post_membership_deny(
    request,
    tribe_id: int,
    group_id: int,
    membership_id: int,
):
    tg = TribeGroup.objects.filter(pk=group_id, tribe_id=tribe_id).first()
    if not tg:
        return 404, {"detail": "TribeGroup not found."}
    if not user_can_manage_group(request.user, tg):
        return 403, {
            "detail": "You do not have permission to deny memberships here."
        }

    with transaction.atomic():
        membership, error = _deny(request, tg, membership_id)
    if error:
        return error
    notify_declined(membership, request.user)

    membership = (
        TribeGroupMembership.objects.select_related(
            "user__eveplayer__primary_character",
        )
        .prefetch_related("characters__character")
        .get(pk=membership.pk)
    )
    return 200, serialize_membership(
        membership,
        include_requirement_status=True,
        include_characters=True,
    )


router.post(PATH, **ROUTE_SPEC)(post_membership_deny)
