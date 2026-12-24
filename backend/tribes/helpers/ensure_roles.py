"""Every active tribe and tribe group has a Discord role its members hold.

The site makes the role when a tribe or group is created there. Groups made
by a migration or in the Django admin have none, and a member added while
Discord was failing can miss theirs. This puts both right, and does nothing
when nothing is missing.

A group with its own external Discord (Fishermen) gets no role here: its
members hold one on that server instead (``tribes.helpers.external_guild``).
"""

import logging

from django.contrib.auth.models import User
from django.db import transaction

from tribes.helpers.structure import free_name, new_auth_group
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

logger = logging.getLogger(__name__)


def ensure_tribe_roles() -> dict[str, int]:
    """Make missing roles, then give them to members who lack theirs."""
    created = 0
    for tribe in Tribe.objects.filter(is_active=True, group=None):
        created += _create_role(tribe)
    # A paused external Discord still counts as having one.
    for tribe_group in TribeGroup.objects.filter(
        is_active=True,
        tribe__is_active=True,
        group=None,
        external_guild=None,
    ):
        created += _create_role(tribe_group)
    given, failed = _give_missing_roles()
    return {"created": created, "given": given, "failed": failed}


def _create_role(owner: Tribe | TribeGroup) -> bool:
    """Same name checks as creating it on the site: a name already in use is
    refused, so nobody is handed an unrelated role."""
    try:
        free_name(owner.name)
        with transaction.atomic():
            locked = type(owner).objects.select_for_update().get(pk=owner.pk)
            # Linked, or renamed to a name that wasn't checked, meanwhile.
            if locked.group_id is not None or locked.name != owner.name:
                return False
            locked.group = new_auth_group(locked.name)
            locked.save(update_fields=["group"])
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Could not make a Discord role for %s %s",
            type(owner).__name__,
            owner.pk,
        )
        return False
    logger.info("Made Discord role %s", locked.name)
    return True


def _give_missing_roles() -> tuple[int, int]:
    active = TribeGroupMembership.objects.filter(
        status=TribeGroupMembership.STATUS_ACTIVE,
        tribe_group__is_active=True,
        tribe_group__tribe__is_active=True,
    )
    wanted = set()
    for path in ("tribe_group__group_id", "tribe_group__tribe__group_id"):
        wanted.update(
            active.exclude(**{path: None}).values_list("user_id", path)
        )
    held = set(
        User.groups.through.objects.filter(
            group_id__in={group_id for _, group_id in wanted}
        ).values_list("user_id", "group_id")
    )
    given = failed = 0
    for user_id, group_id in sorted(wanted - held):
        try:
            given += _give_role(active, user_id, group_id)
        except Exception:  # pylint: disable=broad-exception-caught
            # No linked Discord, left the server, or Discord is failing.
            logger.warning(
                "Could not give role group %s to user %s",
                group_id,
                user_id,
                exc_info=True,
            )
            failed += 1
    return given, failed


def _give_role(active, user_id: int, group_id: int) -> bool:
    # Read again: they may have left since the list was made.
    mine = active.filter(user_id=user_id)
    if not (
        mine.filter(tribe_group__group_id=group_id).exists()
        or mine.filter(tribe_group__tribe__group_id=group_id).exists()
    ):
        return False
    with transaction.atomic():
        User.objects.get(pk=user_id).groups.add(group_id)
    return True
