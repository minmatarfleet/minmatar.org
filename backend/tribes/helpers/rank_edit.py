"""Add, change and remove a tribe group's ranks from the site (#3001).

Chiefs (``user_can_manage_group``) name, order and remove ranks. Giving a
rank its own Discord role, or taking it away, is for structure managers
(``can_manage_structure``, the People Team): it makes an auth group whose
Discord role the rank's holders get (``tribes.helpers.tribe_auth_groups``),
with the same name checks as new tribes and groups (#3002).
"""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils.text import slugify

from tribes.helpers.structure import (
    _free_name,
    _new_auth_group,
    _rename_auth_group,
    _rename_discord_role,
    can_manage_structure,
)
from tribes.models import TribeGroup, TribeGroupMembership, TribeGroupRank

NAME_MAX = 128
CODE_MAX = 64
MAX_RANKS = 20


class RankError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise RankError("Give the rank a name.")
    if len(name) > NAME_MAX:
        raise RankError(f"A rank name is at most {NAME_MAX} characters.")
    return name


def _role_name(group: TribeGroup, rank_name: str) -> str:
    return f"{group.name} {rank_name}"[:150]


def _holders(rank: TribeGroupRank):
    return TribeGroupMembership.objects.filter(
        rank=rank, status=TribeGroupMembership.STATUS_ACTIVE
    ).select_related("user")


def _require_structure(by) -> None:
    if not can_manage_structure(by):
        raise RankError(
            "Only the People Team can give a rank a Discord role.",
            status_code=403,
        )


def _link_role(rank: TribeGroupRank) -> None:
    """Make the rank's auth group (and so its Discord role) and give it to
    the holders. Last in the transaction: Discord isn't rolled back."""
    name = _role_name(rank.tribe_group, rank.name)
    _free_name(name)
    rank.group = _new_auth_group(name)
    rank.save(update_fields=["group"])
    for membership in _holders(rank):
        membership.user.groups.add(rank.group)


def _unlink_role(rank: TribeGroupRank) -> None:
    """Take the rank's group off its holders and unlink it. The auth group
    stays (superusers remove it in the admin if it is no longer wanted)."""
    if rank.group_id is None:
        return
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
        raise RankError("Give the rank a code of letters or numbers.")
    if discord_role:
        _require_structure(by)
    with transaction.atomic():
        if group.ranks.count() >= MAX_RANKS:
            raise RankError(f"A group has at most {MAX_RANKS} ranks.")
        if group.ranks.filter(code=code).exists():
            raise RankError(f"The group already has a rank with code {code}.")
        if sort_order is None:
            last = group.ranks.order_by("-sort_order").first()
            sort_order = (last.sort_order + 10) if last else 10
        try:
            rank = TribeGroupRank.objects.create(
                tribe_group=group,
                name=name,
                code=code,
                sort_order=max(0, sort_order),
            )
        except IntegrityError as exc:
            raise RankError(
                f"The group already has a rank with code {code}."
            ) from exc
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
        _require_structure(by)
    role_rename = None
    with transaction.atomic():
        if sort_order is not None:
            rank.sort_order = max(0, sort_order)
        if name is not None:
            name = _clean_name(name)
            if (
                name != rank.name
                and rank.group_id
                and discord_role is not False
            ):
                new_role = _role_name(rank.tribe_group, name)
                _free_name(new_role, current=rank.group)
                role_rename = (
                    _rename_auth_group(rank.group, new_role),
                    new_role,
                )
            rank.name = name
        rank.save(update_fields=["name", "sort_order"])
        if discord_role is False:
            _unlink_role(rank)
        elif discord_role and rank.group_id is None:
            _link_role(rank)
        if role_rename:
            _rename_discord_role(*role_rename)
    return rank


def remove_rank(rank: TribeGroupRank) -> None:
    """Remove the rank; its holders keep their membership without a rank and
    lose its Discord role."""
    with transaction.atomic():
        _unlink_role(rank)
        rank.delete()
