"""Add, change and remove a tribe group's ranks from the site (#3001).

Chiefs (``user_can_manage_group``) add, rename, order and remove ranks.
Anything that touches a rank's Discord role is for structure managers
(``can_manage_structure``, the People Team): giving a rank a role, taking it
away, and removing a rank that has one. Renaming a rank never renames its
role: roles like "Strategic FC" are referenced elsewhere. Every change
writes an audit entry.

Holders get or lose the role after the change commits
(``tribes.tasks.sync_rank_role``), one by one, so one pilot Discord refuses
doesn't undo the change for everyone or leave a role behind.

Chiefs also give members ranks (``assign_rank``, #3317): a rank with a
Discord role is the People Team's to give, but chiefs may take it off.
"""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils.text import slugify

from audit.helpers import record_audit
from discord.outbox import on_commit_enqueue
from eveonline.helpers.characters.identity import primary_characters_for_users
from tribes.helpers.config import refuse_locked
from tribes.helpers.config_log import log_change
from tribes.helpers.structure import (
    StructureError,
    can_manage_structure,
    free_name,
    new_auth_group,
)
from tribes.tasks import sync_rank_role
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


def role_name_for(group: TribeGroup, rank_name: str) -> str:
    """The name proposed for a new rank role."""
    return f"{group.name} {rank_name}"[:150]


def previous_role(rank: TribeGroupRank):
    """The role this rank had before it was taken off, if no rank uses it."""
    old = rank.unlinked_group
    if old is None or TribeGroupRank.objects.filter(group=old).exists():
        return None
    return old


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
    log_change(
        by,
        "rank",
        f"{verb} rank {rank.name} of {group.tribe.name} / {group.name}",
        group=group,
    )


def _sync_holders_after_commit(group_id: int, user_ids: list[int]) -> None:
    if user_ids:
        on_commit_enqueue(
            sync_rank_role, (group_id, user_ids), f"rank role {group_id}"
        )


def _link_role(rank: TribeGroupRank, role_name: str | None = None) -> None:
    """Link the rank to the role it had before, or to a new one, and give it
    to the holders after commit. Last in the transaction: making a role
    reaches Discord, which isn't rolled back."""
    group = previous_role(rank)
    if group is None:
        name = " ".join((role_name or "").split()) or role_name_for(
            rank.tribe_group, rank.name
        )
        if len(name) > 150:
            raise StructureError("A role name is at most 150 characters.")
        free_name(name)
        group = new_auth_group(name)
    rank.group = group
    rank.unlinked_group = None
    rank.save(update_fields=["group", "unlinked_group"])
    _sync_holders_after_commit(
        group.pk, list(_holders(rank).values_list("user_id", flat=True))
    )


def _unlink_role(rank: TribeGroupRank) -> None:
    """Unlink the rank's role and take it off the holders after commit. The
    auth group stays, and the rank remembers it for linking again."""
    if rank.group_id is None:
        return
    user_ids = list(_holders(rank).values_list("user_id", flat=True))
    group_id = rank.group_id
    rank.group = None
    rank.unlinked_group_id = group_id
    rank.save(update_fields=["group", "unlinked_group"])
    _sync_holders_after_commit(group_id, user_ids)


def add_rank(
    by,
    group: TribeGroup,
    *,
    name: str,
    code: str = "",
    sort_order: int | None = None,
    discord_role: bool = False,
    role_name: str | None = None,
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
            _link_role(rank, role_name)
    return rank


def update_rank(
    by,
    rank: TribeGroupRank,
    *,
    name: str | None = None,
    sort_order: int | None = None,
    discord_role: bool | None = None,
    role_name: str | None = None,
) -> TribeGroupRank:
    refuse_locked(by, rank, "rank")
    if discord_role is not None and discord_role != (
        rank.group_id is not None
    ):
        _require_structure(
            by, "Only the People Team can give a rank a Discord role."
        )
    if name is not None:
        name = _clean_name(name)
    if sort_order is not None:
        _sort_order(sort_order)
    with transaction.atomic():
        if sort_order is not None:
            rank.sort_order = sort_order
        if name is not None:
            rank.name = name
        rank.save(update_fields=["name", "sort_order"])
        _audit(by, rank, "Changed")
        if discord_role is False:
            _unlink_role(rank)
        elif discord_role and rank.group_id is None:
            _link_role(rank, role_name)
    return rank


def remove_rank(by, rank: TribeGroupRank) -> None:
    """Remove the rank; its holders keep their membership without a rank and
    lose its Discord role. A rank with a Discord role is the People Team's
    to remove, as taking the role away is."""
    refuse_locked(by, rank, "rank")
    if rank.group_id is not None:
        _require_structure(
            by, "Only the People Team can remove a rank with a Discord role."
        )
    with transaction.atomic():
        _audit(by, rank, "Removed")
        _unlink_role(rank)
        rank.delete()


def _member_name(membership: TribeGroupMembership) -> str:
    primary = primary_characters_for_users([membership.user_id]).get(
        membership.user_id
    )
    if primary is not None and primary.character_name:
        return primary.character_name
    return membership.user.username


def assign_rank(
    by, membership: TribeGroupMembership, rank: TribeGroupRank | None
) -> TribeGroupMembership:
    """Give an active member one of the group's ranks, or none (#3317).

    Chiefs give and clear ranks without a Discord role. A rank that has
    one grants site permissions (such as Strategic FC) and a role, so giving
    it is for the People Team, as linking the role is. Chiefs may take a
    member off it, to no rank or to a rank without a role (product decision
    on #3462). The membership save syncs the rank's auth group (so its
    Discord role) in the same transaction (``tribes.signals``)."""
    if membership.status != TribeGroupMembership.STATUS_ACTIVE:
        raise StructureError("Only an active member can hold a rank.")
    if rank is not None and rank.tribe_group_id != membership.tribe_group_id:
        raise StructureError("Rank not found.", status_code=404)
    old = membership.rank
    if (old.pk if old else None) == (rank.pk if rank else None):
        return membership
    if rank is not None and rank.group_id is not None:
        _require_structure(
            by, "Only the People Team can give a rank with a Discord role."
        )
    group = membership.tribe_group
    who = _member_name(membership)
    with transaction.atomic():
        membership.rank = rank
        membership.history_changed_by = by
        membership.save(update_fields=["rank"])
        where = f"{group.tribe.name} / {group.name}"
        if rank is None:
            summary = f"Cleared rank {old.name} of {who} in {where}"
        elif old is None:
            summary = f"Gave {who} rank {rank.name} in {where}"
        else:
            summary = (
                f"Moved {who} from rank {old.name} to {rank.name} in {where}"
            )
        record_audit(
            by,
            summary,
            screen="tribe_group_settings",
            tribe_group_id=group.pk,
        )
    return membership
