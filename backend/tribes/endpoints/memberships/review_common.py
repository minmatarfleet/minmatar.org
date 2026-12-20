"""Shared by the chief's review endpoints: the group a chief manages."""

from app.errors import ErrorResponse
from tribes.helpers import user_can_manage_group
from tribes.models import TribeGroup

GROUP = "/{tribe_id}/groups/{group_id}"


def managed_group(request, tribe_id: int, group_id: int):
    """The group, or the 404/403 answer when it is missing or not theirs."""
    group = TribeGroup.objects.filter(pk=group_id, tribe_id=tribe_id).first()
    if group is None:
        return None, (404, ErrorResponse(detail="TribeGroup not found."))
    if not user_can_manage_group(request.user, group):
        return None, (
            403,
            ErrorResponse(detail="Only the group's chiefs can review."),
        )
    return group, None
