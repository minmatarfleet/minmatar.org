"""One endpoint: see the function below."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from authentication import AuthBearer
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_edit, _denied
from campaigns.endpoints.roles_helpers import (
    ROLES_RESPONSE,
    _campaign,
    roles_out,
)
from campaigns.models import CampaignRoleMember
from campaigns.services import roles as role_service


@router.post(
    "/{slug}/roles/{kind}/members/{member_id}/invite",
    response=ROLES_RESPONSE,
    auth=AuthBearer(),
)
def invite_role_member(request, slug: str, kind: str, member_id: int):
    """Send the invite again. A character nobody on the site owns gets an
    Eve mail. Everyone else gets the role DM: with a link to join the coordination
    Discord when they aren't on it ("Invite to Discord"), else as a
    reminder ("Re-invite"). A pending holder already on the server with
    Discord linked is given the Discord role first; ``granted`` says
    whether that happened."""
    campaign, manager, denied = _campaign(request, slug)
    if denied:
        return denied
    if not _can_edit(request.user, campaign, "roles"):
        return _denied(request.user)
    member = get_object_or_404(
        CampaignRoleMember.objects.select_related("role__campaign"),
        id=member_id,
        role__campaign=campaign,
        role__kind=kind,
    )
    try:
        sent = role_service.invite(member)
    except role_service.RoleError as error:
        return 400, {"detail": str(error)}
    return {
        **roles_out(campaign, request.user, manager),
        "granted": sent["granted"],
    }
