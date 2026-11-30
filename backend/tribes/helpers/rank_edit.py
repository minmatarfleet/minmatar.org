"""Add, change and remove a tribe group's ranks from the site (#3001).

Chiefs (``user_can_manage_group``) add, order and remove ranks. Anything
that touches a rank's Discord role is for structure managers
(``can_manage_structure``, the People Team), as for tribes and groups:
giving a rank a role or taking it away, renaming a rank that has one (which
renames the role), and removing such a rank (which takes the role off its
holders). The role is an auth group the holders get
(``tribes.helpers.tribe_auth_groups``), with the same name checks as new
tribes and groups (#3002). Every change writes an audit entry.
"""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils.text import slugify

from audit.helpers import record_audit
from tribes.helpers.structure import (
    StructureError,
    can_manage_structure,
    free_name,
    new_auth_group,
    rename_auth_group,
    rename_discord_role,
)
from tribes.helpers.tribe_auth_groups import sync_membership_rank_auth_groups
from tribes.models import TribeGroup, TribeGroupMembership, TribeGroupRank

NAME_MAX = 128
CODE_MAX = 64
MAX_RANKS = 20
# MySQL's unsigned int would 500 above 2**32 - 1.
SORT_ORDER_MAX = 1_000_000


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise StructureError("Give the rank a name.")
    if len(name) > NAME_MAX:
        raise StructureError(f"A rank name is at most {NAME_MAX} characters.")
    return name


def _role_name(group: TribeGroup, rank_name: str) -> str:
    return f"{group.name} {rank_name}"[:150]


def _holders(rank: TribeGroupRank):
    return TribeGroupMembership.objects.filter(
        rank=rank, status=TribeGroupMembership.STATUS_ACTIVE
    ).select_related("user")


def _require_structure(by, message: str) -> None:
    if not can_manage_structure(by):
        raise StructureError(message, status_code=403)


def _sort_order(value: int) -> int:
    if not 0 <= value <= SORT_ORDER_MAX:
        raise StructureError(f"Order is 0 to {SORT_ORDER_MAX:,}.")
    return value


def _audit(by, rank: TribeGroupRank, verb: str) -> None:
    group = rank.tribe_group
    record_audit(
        by, f"{verb} rank {rank.name} of {group.tribe.name} / {group.name}"
    )


def _link_role(rank: TribeGroupRank) -> None:
    """Make the rank's auth group (and so its Discord role) and give it to
    the holders. Last in the transaction: Discord isn't rolled back."""
    name = _role_name(rank.tribe_group, rank.name)
    free_name(name)
    rank.group = new_auth_group(name)
    rank.save(update_fields=["group"])
    for membership in _holders(rank):
        sync_membership_rank_auth_groups(membership)


def _unlink_role(rank: TribeGroupRank) -> None:
    """Take the rank's group off its holders and unlink it. The auth group
    stays (superusers remove it in the admin if it is no longer wanted)."""
    if rank.group_id is None:
        return
    # Removed directly: sync_membership_rank_auth_groups only removes groups
    # that are still linked to a rank, and this one is about to stop being.
    for membership in _holders(rank):
        membership.user.groups.remove(rank.group_id)
    rank.group = None
    rank.save(update_fields=["group"])


def add_rank(
    by,
    group: TribeGroup,
    *,
    name: str,
    code: str = "",
    sort_order: int | None = None,
    discord_role: bool = False,
) -> TribeGroupRank:
    name = _clean_name(name)
    code = slugify(code or name)[:CODE_MAX]
    if not code:
        raise StructureError("Give the rank a code of letters or numbers.")
    if discord_role:
        _require_structure(
            by, "Only the People Team can give a rank a Discord role."
        )
    if sort_order is not None:
        _sort_order(sort_order)
    with transaction.atomic():
        if group.ranks.count() >= MAX_RANKS:
            raise StructureError(f"A group has at most {MAX_RANKS} ranks.")
        if group.ranks.filter(code=code).exists():
            raise StructureError(
                f"The group already has a rank with code {code}."
            )
        if sort_order is None:
            last = group.ranks.order_by("-sort_order").first()
            sort_order = (last.sort_order + 10) if last else 10
        try:
            rank = TribeGroupRank.objects.create(
                tribe_group=group,
                name=name,
                code=code,
                sort_order=sort_order,
            )
        except IntegrityError as exc:
            raise StructureError(
                f"The group already has a rank with code {code}."
            ) from exc
        _audit(by, rank, "Added")
        if discord_role:
            _link_role(rank)
    return rank


def update_rank(
    by,
    rank: TribeGroupRank,
    *,
    name: str | None = None,
    sort_order: int | None = None,
    discord_role: bool | None = None,
) -> TribeGroupRank:
    if discord_role is not None and discord_role != (
        rank.group_id is not None
    ):
        _require_structure(
            by, "Only the People Team can give a rank a Discord role."
        )
    if name is not None:
        name = _clean_name(name)
        if name != rank.name and rank.group_id and discord_role is not False:
            # Renames the live Discord role: the same rule as renaming a
            # tribe or group (update_tribe_group).
            _require_structure(
                by,
                "Only the People Team can rename a rank with a Discord role.",
            )
    if sort_order is not None:
        _sort_order(sort_order)
    role_rename = None
    with transaction.atomic():
        if sort_order is not None:
            rank.sort_order = sort_order
        if name is not None:
            if (
                name != rank.name
                and rank.group_id
                and discord_role is not False
            ):
                new_role = _role_name(rank.tribe_group, name)
                free_name(new_role, current=rank.group)
                role_rename = (
                    rename_auth_group(rank.group, new_role),
                    new_role,
                )
            rank.name = name
        rank.save(update_fields=["name", "sort_order"])
        _audit(by, rank, "Changed")
        if discord_role is False:
            _unlink_role(rank)
        elif discord_role and rank.group_id is None:
            _link_role(rank)
        if role_rename:
            rename_discord_role(*role_rename)
    return rank


def remove_rank(by, rank: TribeGroupRank) -> None:
    """Remove the rank; its holders keep their membership without a rank and
    lose its Discord role. A rank with a Discord role is the People Team's
    to remove, as taking the role away is."""
    if rank.group_id is not None:
        _require_structure(
            by, "Only the People Team can remove a rank with a Discord role."
        )
    with transaction.atomic():
        _audit(by, rank, "Removed")
        _unlink_role(rank)
        rank.delete()
