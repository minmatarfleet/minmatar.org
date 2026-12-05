"""Keep the bracket Discord roles in step with PilotTimezone.

Each bracket is an auth group; discord.signals mirrors group membership to
the Discord role and aborts the change when Discord fails
(docs/auth/discord-groups.md). This module is the desired-state reconciler
for that source: eligible pilots hold their brackets' groups, nobody else
holds any. A failed add or remove is retried on the next run.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

from django.contrib.auth.models import Group, User
from django.db import transaction
from django.dispatch import receiver

from discord.exceptions import DiscordRoleAssignmentError
from timezones.brackets import BRACKET_CODES
from timezones.models import PilotTimezone, TimezoneRole
from timezones.services import pilot_timezone_changed

logger = logging.getLogger(__name__)


def existing_groups() -> dict[str, Group]:
    """Bracket code -> auth group, for the groups created so far."""
    return {
        role.code: role.group
        for role in TimezoneRole.objects.select_related("group")
    }


def ensure_groups() -> dict[str, Group]:
    """Bracket code -> auth group, creating any that are missing.

    Creating a group creates (or adopts, by name) its Discord role, so only
    the scheduled reconcile does this, never a request.
    """
    roles = existing_groups()
    for code in BRACKET_CODES:
        if code in roles:
            continue
        group, _ = Group.objects.get_or_create(name=code)
        TimezoneRole.objects.create(code=code, group=group)
        roles[code] = group
        logger.info("Created timezone role group %s", code)
    return roles


def desired_brackets(user_ids: Iterable[int] | None = None) -> dict[int, set]:
    rows = PilotTimezone.objects.filter(eligible=True)
    if user_ids is not None:
        rows = rows.filter(user_id__in=list(user_ids))
    return {
        user_id: set(brackets or [])
        for user_id, brackets in rows.values_list("user_id", "brackets")
    }


@dataclass
class RoleCoverage:
    """One bracket: who holds its group now, and who the reconcile
    gives it to (eligible pilots whose brackets include it)."""

    group_id: int | None = None
    holders: set[int] = field(default_factory=set)
    expected: set[int] = field(default_factory=set)

    @property
    def missing(self) -> set[int]:
        return self.expected - self.holders

    @property
    def extra(self) -> set[int]:
        return self.holders - self.expected


def role_coverage() -> dict[str, RoleCoverage]:
    """Bracket code -> RoleCoverage, from the reconciler's own rule
    (``existing_groups`` and ``desired_brackets``), so a report on the
    roles can't drift from what ``apply_roles`` does."""
    coverage = {code: RoleCoverage() for code in BRACKET_CODES}
    codes_by_group = {}
    for code, group in existing_groups().items():
        if code in coverage:
            coverage[code].group_id = group.id
            codes_by_group[group.id] = code
    memberships = User.groups.through.objects.filter(
        group_id__in=list(codes_by_group)
    ).values_list("user_id", "group_id")
    for user_id, group_id in memberships:
        coverage[codes_by_group[group_id]].holders.add(user_id)
    for user_id, brackets in desired_brackets().items():
        for code in brackets & set(coverage):
            coverage[code].expected.add(user_id)
    return coverage


def apply_roles(user_ids: Iterable[int] | None = None) -> Counter:
    """Add and remove bracket groups so membership matches PilotTimezone.

    With ``user_ids`` None, reconciles everyone (eligible pilots and anyone
    holding a bracket group) and creates missing groups first. With
    ``user_ids``, uses only the groups that already exist.
    """
    outcome: Counter = Counter()
    groups = ensure_groups() if user_ids is None else existing_groups()
    if not groups:
        return outcome
    group_codes = {group.id: code for code, group in groups.items()}
    if user_ids is not None:
        user_ids = {int(uid) for uid in user_ids}
    desired = desired_brackets(user_ids)

    held: dict[int, set] = {}
    memberships = User.groups.through.objects.filter(
        group_id__in=list(group_codes)
    )
    if user_ids is not None:
        memberships = memberships.filter(user_id__in=user_ids)
    for user_id, group_id in memberships.values_list("user_id", "group_id"):
        held.setdefault(user_id, set()).add(group_codes[group_id])

    targets = set(desired) | set(held)
    users = User.objects.in_bulk(list(targets))
    for user_id in sorted(targets):
        user = users.get(user_id)
        if user is None:
            continue
        want = desired.get(user_id, set()) & set(groups)
        have = held.get(user_id, set())
        for code in sorted(want - have):
            outcome[_change(user, groups[code], add=True)] += 1
        for code in sorted(have - want):
            outcome[_change(user, groups[code], add=False)] += 1
    return outcome


def _change(user: User, group: Group, add: bool) -> str:
    try:
        # A savepoint, so a refused change leaves the caller's transaction
        # usable.
        with transaction.atomic():
            if add:
                user.groups.add(group)
            else:
                user.groups.remove(group)
    except DiscordRoleAssignmentError as e:
        # The next run retries; Django membership is unchanged.
        logger.warning(
            "Could not %s timezone role %s for user %s: %s",
            "add" if add else "remove",
            group.name,
            user.id,
            e,
        )
        return "failed"
    logger.info(
        "%s timezone role %s for user %s",
        "Added" if add else "Removed",
        group.name,
        user.id,
    )
    return "added" if add else "removed"


@receiver(pilot_timezone_changed, dispatch_uid="timezones_apply_discord_roles")
def apply_on_change(
    sender, instance, **kwargs
):  # pylint: disable=unused-argument
    apply_roles([instance.user_id])
