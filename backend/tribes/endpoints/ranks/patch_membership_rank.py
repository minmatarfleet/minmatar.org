"""PATCH "/groups/{group_id}/memberships/{membership_id}/rank" - give a member a rank, or none (#3317)."""

import logging

import requests

from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.exceptions import DiscordRoleAssignmentError
from tribes.endpoints.ranks.schemas import MembershipRankIn, MembershipRankOut
from tribes.helpers.permissions import load_managed_group
from tribes.helpers.rank_edit import assign_rank
from tribes.helpers.structure import StructureError
from tribes.models import TribeGroupMembership

logger = logging.getLogger(__name__)

PATH = "/groups/{group_id}/memberships/{membership_id}/rank"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Give a member one of the group's ranks, or clear it (chiefs; giving a rank with a Discord role: People Team)",
    "response": {
        200: MembershipRankOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        502: ErrorResponse,
    },
    "auth": AuthBearer(),
}

DISCORD_FAILED = (
    "Discord didn't update the member's role, so their rank was not "
    "changed. Try again in a minute."
)


def patch_membership_rank(
    request, group_id: int, membership_id: int, payload: MembershipRankIn
):
    group, refused = load_managed_group(
        request.user,
        group_id,
        "Only the group's chiefs can change its members' ranks.",
        # The People Team gives ranks with a Discord role without leading
        # the group. Chiefs may take one off, not give it.
        allow_structure=True,
    )
    if refused:
        return refused
    membership = (
        TribeGroupMembership.objects.filter(
            pk=membership_id, tribe_group=group
        )
        .select_related("rank", "user", "tribe_group__tribe")
        .first()
    )
    if membership is None:
        return 404, {"detail": "Member not found."}
    rank = None
    if payload.rank_id is not None:
        rank = group.ranks.filter(pk=payload.rank_id).first()
        if rank is None:
            return 404, {"detail": "Rank not found."}
    try:
        assign_rank(request.user, membership, rank)
    except StructureError as exc:
        return exc.status_code, {"detail": str(exc)}
    except (requests.RequestException, DiscordRoleAssignmentError):
        # The membership save is atomic, so the rank stays as it was.
        logger.warning(
            "Discord refused a rank change for membership %s",
            membership_id,
            exc_info=True,
        )
        return 502, {"detail": DISCORD_FAILED}
    return {
        "membership_id": membership.pk,
        "rank_id": rank.pk if rank else None,
        "rank_name": rank.name if rank else None,
    }
