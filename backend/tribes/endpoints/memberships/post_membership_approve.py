"""POST "/{tribe_id}/groups/{group_id}/memberships/{membership_id}/approve"."""

import logging

from django.db import transaction
from django.utils import timezone
from ninja import Router

from authentication import AuthBearer
from discord.exceptions import DiscordRoleAssignmentError
from tribes.endpoints.memberships.schemas import (
    ApproveMembershipRequest,
    MembershipSchema,
    body_spec,
    optional_body,
)
from tribes.endpoints.memberships.serializers import serialize_membership
from tribes.helpers import user_can_manage_group
from tribes.helpers.membership_decisions import MESSAGE_MAX, notify_approved
from tribes.models import TribeGroup, TribeGroupMembership

logger = logging.getLogger(__name__)

PATH = "/{tribe_id}/groups/{group_id}/memberships/{membership_id}/approve"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Approve a pending membership (chief only).",
    "description": (
        "DMs the pilot the welcome note: the one sent, else the group's "
        "default."
    ),
    "response": {
        200: MembershipSchema,
        400: dict,
        403: dict,
        404: dict,
        502: dict,
    },
    "auth": AuthBearer(),
    "openapi_extra": body_spec(ApproveMembershipRequest),
}

router = Router(tags=["Tribes - Memberships"])

NOT_ON_DISCORD = (
    "Couldn't give the Discord role: the pilot isn't on our Discord "
    "server. The application is still pending."
)
DISCORD_FAILED = (
    "Couldn't give the Discord role, so the application is still pending. "
    "Try again in a minute."
)


def discord_role_error(user) -> str:
    """Plain reason the group's Discord role couldn't be given to ``user``."""
    if getattr(user, "discord_user", None) is None:
        return NOT_ON_DISCORD
    return DISCORD_FAILED


def post_membership_approve(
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
            "detail": "You do not have permission to approve memberships here."
        }

    membership = TribeGroupMembership.objects.filter(
        pk=membership_id, tribe_group=tg
    ).first()
    if not membership:
        return 404, {"detail": "Membership not found."}
    if membership.status != TribeGroupMembership.STATUS_PENDING:
        return 400, {
            "detail": f"Cannot approve a membership with status '{membership.status}'."
        }

    payload, error = optional_body(request, ApproveMembershipRequest)
    if error:
        return 400, {"detail": error}
    note = payload.note
    if note is None:
        note = tg.welcome_note
    note = (note or "").strip()
    if len(note) > MESSAGE_MAX:
        return 400, {
            "detail": f"The note must be at most {MESSAGE_MAX} characters."
        }

    membership.status = TribeGroupMembership.STATUS_ACTIVE
    membership.reapply_after = None
    membership.history_message = note
    membership.approved_by = request.user
    membership.approved_at = timezone.now()
    membership.history_changed_by = request.user
    try:
        # The save adds the tribe's auth groups, which give the Discord role.
        # When that fails the whole approval rolls back and stays pending.
        with transaction.atomic():
            membership.save()
    except DiscordRoleAssignmentError:
        logger.warning(
            "Discord role failed approving membership %s", membership.pk
        )
        return 502, {"detail": discord_role_error(membership.user)}

    # A chief adding themselves needs no welcome.
    if membership.user_id != request.user.pk:
        notify_approved(membership, request.user, note)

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


router.post(PATH, **ROUTE_SPEC)(post_membership_approve)
