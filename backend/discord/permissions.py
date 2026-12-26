"""A member's permissions in a channel, the way Discord computes them."""

from __future__ import annotations

ADMINISTRATOR = 1 << 3
ALL_PERMISSIONS = (1 << 53) - 1
VIEW_CHANNEL = 1 << 10
MEMBER_OVERWRITE = 1


def channel_permissions(
    *,
    guild_id: int,
    user_id: int,
    roles: list[dict],
    member_role_ids: list,
    overwrites: list[dict],
) -> int:
    """@everyone and the member's roles, then the channel's @everyone, role
    and member overwrites. Administrator means everything."""
    by_id = {int(role["id"]): int(role["permissions"]) for role in roles}
    member_roles = {int(role_id) for role_id in member_role_ids}
    perms = by_id.get(guild_id, 0)
    for role_id in member_roles:
        perms |= by_id.get(role_id, 0)
    if perms & ADMINISTRATOR:
        return ALL_PERMISSIONS
    by_target = {int(o["id"]): o for o in overwrites}

    def apply(allow: int, deny: int) -> None:
        nonlocal perms
        perms = (perms & ~deny) | allow

    everyone = by_target.get(guild_id)
    if everyone:
        apply(int(everyone["allow"]), int(everyone["deny"]))
    allow = deny = 0
    for role_id in member_roles:
        overwrite = by_target.get(role_id)
        if overwrite and overwrite.get("type") != MEMBER_OVERWRITE:
            allow |= int(overwrite["allow"])
            deny |= int(overwrite["deny"])
    apply(allow, deny)
    member = by_target.get(user_id)
    if member and member.get("type") == MEMBER_OVERWRITE:
        apply(int(member["allow"]), int(member["deny"]))
    return perms
