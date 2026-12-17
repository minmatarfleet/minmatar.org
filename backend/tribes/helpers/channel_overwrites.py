"""Give a new tribe role the channel access an old one had.

Discord channel permission overwrites are not managed by the site. When a
tribe's members move to another tribe's role (``move_groups``), every
channel overwrite that names the old role is copied to the new role, with
the same allow and deny bits, before anyone loses the old role. The old
overwrite is left in place (its role is empty after the move), so moving
back restores access with nothing to copy.
"""

from __future__ import annotations

from dataclasses import dataclass

ROLE_OVERWRITE = 0


@dataclass
class OverwriteCopy:
    channel_id: int
    channel_name: str
    allow: str
    deny: str


def overwrites_to_copy(channels, from_role_id, to_role_id) -> list:
    """Channels where ``from_role_id`` has an overwrite ``to_role_id`` lacks.

    ``channels`` is Discord's raw channel list. ``to_role_id`` may be None
    (the role doesn't exist yet in a dry run): then every overwrite of the
    old role is listed.
    """
    copies = []
    for channel in channels:
        overwrites = channel.get("permission_overwrites") or []
        source = _role_overwrite(overwrites, from_role_id)
        if source is None:
            continue
        if to_role_id and _role_overwrite(overwrites, to_role_id):
            continue
        copies.append(
            OverwriteCopy(
                channel_id=int(channel["id"]),
                channel_name=str(channel.get("name", "")),
                allow=str(source.get("allow", "0")),
                deny=str(source.get("deny", "0")),
            )
        )
    return copies


def _role_overwrite(overwrites, role_id):
    for overwrite in overwrites:
        if int(overwrite.get("type", -1)) != ROLE_OVERWRITE:
            continue
        if str(overwrite.get("id")) == str(role_id):
            return overwrite
    return None
