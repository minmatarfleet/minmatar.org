"""DELETE "/{tribe_id}/groups/{group_id}/memberships/{membership_id}" - leave or remove."""

from django.db import transaction
from django.utils import timezone
from ninja import Router

from authentication import AuthBearer
from tribes.helpers import user_can_manage_group
from tribes.helpers.membership_decisions import locked_membership
from tribes.models import (
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipCharacterHistory,
)

PATH = "/{tribe_id}/groups/{group_id}/memberships/{membership_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Leave (own) or remove (chief) a tribe group membership.",
    "response": {200: dict, 403: dict, 404: dict},
    "auth": AuthBearer(),
}

router = Router(tags=["Tribes - Memberships"])


def _end_membership(request, tg, membership_id: int, inactive: bool):
    """End the membership. Call inside atomic(): the row stays locked, so a
    chief's decision landing now can't undo this one, and a Discord failure
    (docs/auth/discord-groups.md) leaves the membership whole."""
    membership = locked_membership(tg, membership_id)
    if not membership:
        return 404, {"detail": "Membership not found."}

    is_own = membership.user_id == request.user.pk
    is_manager = user_can_manage_group(request.user, tg)

    if not is_own and not is_manager:
        return 403, {"detail": "You cannot remove this membership."}

    now = timezone.now()
    is_forced_removal = is_manager and not is_own

    if is_forced_removal:
        # "Mark inactive" ends the membership without calling it a removal.
        inactive_reason = "inactive" if inactive else "removed"
        leave_reason = (
            TribeGroupMembershipCharacterHistory.LEAVE_REASON_REMOVED
        )
        membership.removed_by = request.user
    else:
        inactive_reason = "left"
        leave_reason = (
            TribeGroupMembershipCharacterHistory.LEAVE_REASON_VOLUNTARY
        )

    # Write history row for each currently committed character before clearing them.
    current_chars = list(
        membership.characters.select_related("character").all()
    )
    char_history = [
        TribeGroupMembershipCharacterHistory(
            membership=membership,
            character=mc.character,
            action=TribeGroupMembershipCharacterHistory.ACTION_REMOVED,
            at=now,
            by=request.user,
            leave_reason=leave_reason,
        )
        for mc in current_chars
    ]
    TribeGroupMembershipCharacterHistory.objects.bulk_create(char_history)

    # Remove all current character links.
    membership.characters.all().delete()

    membership.status = TribeGroupMembership.STATUS_INACTIVE
    membership.left_at = now
    membership.history_inactive_reason = inactive_reason
    membership.history_changed_by = request.user
    membership.save()

    return 200, {"detail": "Membership ended."}


def delete_membership(
    request,
    tribe_id: int,
    group_id: int,
    membership_id: int,
    inactive: bool = False,
):
    tg = TribeGroup.objects.filter(pk=group_id, tribe_id=tribe_id).first()
    if not tg:
        return 404, {"detail": "TribeGroup not found."}

    # The lock is the transaction's first read, so what follows sees any
    # decision that landed while it waited.
    with transaction.atomic():
        return _end_membership(request, tg, membership_id, inactive)


router.delete(PATH, **ROUTE_SPEC)(delete_membership)
