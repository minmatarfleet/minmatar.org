"""Shared by the group ranks endpoints (#3001)."""

from django.db.models import Count, Q

from tribes.helpers.permissions import load_managed_group
from tribes.helpers.structure import can_manage_structure
from tribes.models import TribeGroup, TribeGroupMembership


def load_group(request, group_id: int):
    """(group, None), or (None, (status, body)) for unknown or refused."""
    return load_managed_group(
        request.user,
        group_id,
        "Only the group's chiefs can change its ranks.",
        # The People Team links ranks to Discord roles without leading the group.
        allow_structure=True,
    )


def ranks_payload(request, group: TribeGroup) -> dict:
    ranks = (
        group.ranks.select_related("group")
        .annotate(
            holders=Count(
                "memberships",
                filter=Q(
                    memberships__status=TribeGroupMembership.STATUS_ACTIVE
                ),
            )
        )
        .order_by("sort_order", "name")
    )
    return {
        "ranks": [
            {
                "id": rank.pk,
                "name": rank.name,
                "code": rank.code,
                "sort_order": rank.sort_order,
                "discord_role": rank.group.name if rank.group_id else None,
                "holders": rank.holders,
            }
            for rank in ranks
        ],
        "can_link_roles": can_manage_structure(request.user),
    }
