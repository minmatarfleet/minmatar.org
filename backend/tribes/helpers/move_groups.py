"""Move tribe groups into another tribe, keeping every row and code.

Driven by ``manage.py move_tribe_groups`` (docs/tribes/moving-groups.md).
A group moves as a row: memberships, history, ranks, invitations, events,
hosted fleets and posts, its external server binding and its own auth group
(Discord role) all stay on it, and its ``code`` never changes, so reports,
pilot features and bindings keep working.

What changes is the tribe-level side:

- the target tribe can be created here, with a ``Tribe - <Name>`` auth group
  whose Discord role the ``group_post_save`` signal makes;
- chief volunteer offers for a moved group follow it to the target tribe;
- each pilot with a membership in a moved group gets the target tribe's role
  when they hold an active membership there, and loses a source tribe's role
  when they no longer hold one there. Roles change through ``user.groups``,
  so the Discord signal runs; a Discord failure leaves that one pilot as they
  were and is reported, and running the same command again retries it;
- with ``archive_empty``, a source tribe left with no groups is archived:
  its chief seat and pending tribe-chief offers close, and its (now empty)
  auth group and Discord role stay, so channel permissions can be moved by
  hand.

Nothing is written unless ``apply`` is true. The dry run reads the same
data, including the Discord role list for the new tribe's name, and prints
the same plan.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from django.contrib.auth.models import Group, User
from django.db import transaction
from django.utils import timezone

from audit.helpers import record_audit
from discord.client import DiscordClient
from discord.models import DiscordRole
from tribes.helpers.channel_overwrites import overwrites_to_copy
from tribes.helpers.structure import StructureError, free_name, new_auth_group
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupMembership,
)

logger = logging.getLogger(__name__)

TRIBE_AUTH_PREFIX = "Tribe - "


class MoveError(Exception):
    """The move can't start; nothing was written."""


@dataclass
class MoveReport:
    applied: bool
    lines: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    role_adds: int = 0
    role_removes: int = 0
    # Prints each line as it happens, so a long run can be watched live.
    echo: Callable[[str], None] | None = None

    def info(self, message: str) -> None:
        logger.info("move_tribe_groups: %s", message)
        self.lines.append(message)
        if self.echo is not None:
            self.echo(message)

    def fail(self, message: str) -> None:
        logger.warning("move_tribe_groups: %s", message)
        self.failures.append(message)
        self.lines.append(f"FAILED: {message}")
        if self.echo is not None:
            self.echo(f"FAILED: {message}")


@dataclass
class MovePlan:
    to_slug: str
    codes: list[str]
    from_slugs: list[str]
    create_name: str = ""
    chief_username: str = ""
    channel_from: str = ""
    archive_empty: bool = False
    overwrites_from: str = ""
    restore_target: bool = False


def move_tribe_groups(
    plan: MovePlan, *, apply: bool, by=None, echo=None
) -> MoveReport:
    """Run (or, without ``apply``, describe) the move. Idempotent.

    ``echo`` gets each line as it happens (the command passes stdout).
    """
    report = MoveReport(applied=apply, echo=echo)
    verb = "" if apply else "would "
    groups = _groups(plan.codes)
    sources = _source_tribes(plan.from_slugs)
    target = Tribe.objects.filter(slug=plan.to_slug).first()
    _check(plan, groups, sources, target)
    chief = _chief(plan.chief_username)

    if target is None:
        target = _create_target(plan, report, apply, by)
    _restore(target, plan.restore_target, report, apply, verb)
    _set_chief(target, chief, report, apply, verb)
    _take_channel(target, plan.channel_from, sources, report, apply, verb)
    if plan.overwrites_from:
        source = next(t for t in sources if t.slug == plan.overwrites_from)
        _copy_overwrites(source, target, report, apply, verb)
        if report.failures:
            report.info(
                "stopped before moving anyone: fix the channel permission "
                "failures above (or copy them by hand), then run the same "
                "command again"
            )
            return report

    for group in groups:
        _move_group(group, target, report, apply, verb)
    _move_volunteer_offers(groups, target, report, apply, verb)

    sync_tribes = [target] + [t for t in sources if t.pk != target.pk]
    _sync_roles(groups, target, sync_tribes, report, apply, verb)

    if plan.archive_empty:
        for tribe in sources:
            _archive_if_empty(tribe, groups, report, apply, verb)

    _chief_membership_note(target, chief, groups, report)
    if apply and by is not None:
        record_audit(
            by,
            f"Moved {', '.join(plan.codes)} to tribe {plan.to_slug}",
            screen="tribes",
        )
    report.info(
        f"Tribe roles: {report.role_adds} {verb}add, "
        f"{report.role_removes} {verb}remove, "
        f"{len(report.failures)} failed"
    )
    return report


# ── Checks ──────────────────────────────────────────────────────────────


def _groups(codes: list[str]) -> list[TribeGroup]:
    if not codes:
        raise MoveError("Name at least one group code.")
    found = {
        group.code: group
        for group in TribeGroup.objects.select_related("tribe").filter(
            code__in=codes
        )
    }
    missing = [code for code in codes if code not in found]
    if missing:
        raise MoveError(f"No group with code {', '.join(missing)}.")
    return [found[code] for code in codes]


def _source_tribes(slugs: list[str]) -> list[Tribe]:
    if not slugs:
        raise MoveError("Name the tribes the groups come from (--from).")
    found = {t.slug: t for t in Tribe.objects.filter(slug__in=slugs)}
    missing = [slug for slug in slugs if slug not in found]
    if missing:
        raise MoveError(f"No tribe with slug {', '.join(missing)}.")
    return [found[slug] for slug in slugs]


def _check(plan, groups, sources, target) -> None:
    if target is None and not plan.create_name:
        raise MoveError(
            f"No tribe with slug {plan.to_slug}. Pass --create-name to "
            "create it."
        )
    if target is not None and not target.is_active and not plan.restore_target:
        raise MoveError(
            f"{target.name} is archived. Pass --restore-target to restore it."
        )
    allowed = {t.pk for t in sources}
    if target is not None:
        allowed.add(target.pk)
    for group in groups:
        if group.tribe_id not in allowed:
            raise MoveError(
                f"{group.code} is in {group.tribe.name}, which is not a "
                "--from tribe."
            )
        if target is None or group.tribe_id == target.pk:
            continue
        clash = (
            TribeGroup.objects.filter(tribe=target, name__iexact=group.name)
            .exclude(pk=group.pk)
            .exists()
        )
        if clash:
            raise MoveError(
                f"{target.name} already has a group called {group.name}."
            )
    for option, value in (
        ("--channel-from", plan.channel_from),
        ("--overwrites-from", plan.overwrites_from),
    ):
        if value and value not in plan.from_slugs:
            raise MoveError(f"{option} must be one of the --from tribes.")


def _chief(username: str):
    if not username:
        return None
    user = User.objects.filter(username=username).first()
    if user is None:
        raise MoveError(f"No user called {username}.")
    return user


# ── Target tribe ────────────────────────────────────────────────────────


def _create_target(plan, report, apply, by) -> Tribe:
    auth_name = f"{TRIBE_AUTH_PREFIX}{plan.create_name}"
    try:
        # Reads the Discord role list: a name any role already has is refused.
        free_name(auth_name)
    except StructureError as error:
        raise MoveError(str(error)) from error
    if not apply:
        report.info(
            f"would create tribe {plan.create_name} ({plan.to_slug}) with "
            f"auth group {auth_name!r}; its Discord role is made on save"
        )
        return Tribe(name=plan.create_name, slug=plan.to_slug)
    with transaction.atomic():
        tribe = Tribe.objects.create(name=plan.create_name, slug=plan.to_slug)
        if by is not None:
            record_audit(
                by, f"Created tribe {plan.create_name}", screen="tribes"
            )
        # Last: the signal makes the Discord role, which can't be rolled back.
        tribe.group = new_auth_group(auth_name)
        tribe.save(update_fields=["group", "updated_at"])
    report.info(
        f"created tribe {tribe.name} ({tribe.slug}) pk={tribe.pk} with "
        f"auth group {auth_name!r}"
    )
    return tribe


def _restore(target, restore, report, apply, verb) -> None:
    if not restore or target.pk is None or target.is_active:
        return
    report.info(f"{verb}restore {target.name}")
    if apply:
        target.is_active = True
        target.save(update_fields=["is_active", "updated_at"])


def _role_id(tribe):
    if not tribe.group_id:
        return None
    return (
        DiscordRole.objects.filter(group_id=tribe.group_id)
        .values_list("role_id", flat=True)
        .first()
    )


def _copy_overwrites(source, target, report, apply, verb) -> None:
    """Give the target's role every channel permission the source's has.

    Runs before any pilot's role changes, so nobody loses a channel.
    """
    from_role = _role_id(source)
    if not from_role:
        report.info(f"{source.name} has no Discord role; no channels to copy")
        return
    to_role = _role_id(target)
    if apply and not to_role:
        report.fail(f"{target.name} has no Discord role yet to copy onto")
        return
    client = DiscordClient()
    try:
        channels = client.get_guild_channels_raw(client.guild_id)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("move_tribe_groups: channel list failed")
        report.fail("could not read the Discord channel list")
        return
    copies = overwrites_to_copy(channels, from_role, to_role)
    if not copies:
        report.info(f"no channel permissions to copy from {source.name}")
    for copy in copies:
        line = (
            f"#{copy.channel_name} ({copy.channel_id}): allow={copy.allow} "
            f"deny={copy.deny}"
        )
        if not apply:
            report.info(f"would copy channel permission {line}")
            continue
        try:
            client.set_channel_role_overwrite(
                copy.channel_id, to_role, copy.allow, copy.deny
            )
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("move_tribe_groups: overwrite copy failed")
            report.fail(f"copy channel permission {line}")
            continue
        report.info(f"copied channel permission {line}")


def _set_chief(target, chief, report, apply, verb) -> None:
    if chief is None or target.chief_id == chief.pk:
        return
    if target.chief_id:
        report.info(
            f"{target.name} already has a chief; leaving it "
            f"(asked for {chief.username})"
        )
        return
    report.info(f"{verb}set {target.name} chief to {chief.username}")
    if apply:
        target.chief = chief
        target.save(update_fields=["chief", "updated_at"])


def _take_channel(target, channel_from, sources, report, apply, verb) -> None:
    if not channel_from:
        return
    source = next(t for t in sources if t.slug == channel_from)
    if not source.discord_channel_id:
        return
    if target.discord_channel_id:
        report.info(f"{target.name} already has a channel; leaving it")
        return
    report.info(
        f"{verb}move the tribe announcement channel from {source.name} "
        f"to {target.name}"
    )
    if apply:
        target.discord_channel_id = source.discord_channel_id
        target.save(update_fields=["discord_channel_id", "updated_at"])
        source.discord_channel_id = None
        source.save(update_fields=["discord_channel_id", "updated_at"])


# ── Groups ──────────────────────────────────────────────────────────────


def _move_group(group, target, report, apply, verb) -> None:
    if target.pk is not None and group.tribe_id == target.pk:
        report.info(f"{group.code} is already in {target.name}")
        return
    active = TribeGroupMembership.objects.filter(
        tribe_group=group, status=TribeGroupMembership.STATUS_ACTIVE
    ).count()
    report.info(
        f"{verb}move {group.code} ({group.name}, {active} active) from "
        f"{group.tribe.name} to {target.name}"
    )
    if apply:
        group.tribe = target
        group.save(update_fields=["tribe"])


def _move_volunteer_offers(groups, target, report, apply, verb) -> None:
    offers = TribeChiefVolunteer.objects.filter(
        tribe_group__in=groups
    ).exclude(tribe_id=target.pk)
    count = offers.count()
    if not count:
        return
    report.info(f"{verb}point {count} group chief offer(s) at {target.name}")
    if apply:
        offers.update(tribe_id=target.pk)


# ── Tribe roles ─────────────────────────────────────────────────────────


def _sync_roles(groups, target, tribes, report, apply, verb) -> None:
    moved_ids = {group.pk for group in groups}
    user_ids = set(
        TribeGroupMembership.objects.filter(
            tribe_group_id__in=moved_ids
        ).values_list("user_id", flat=True)
    )
    auth = {
        tribe.pk: (Group.objects.filter(pk=tribe.group_id).first())
        for tribe in tribes
        if tribe.group_id
    }
    for user in User.objects.filter(pk__in=user_ids).order_by("pk"):
        active = _active_tribe_ids(user, moved_ids, target)
        for tribe in tribes:
            if tribe.pk is None:
                # Dry run of a tribe that doesn't exist yet: nobody holds
                # its role, so everyone active in a moved group gains it.
                if active.get("target"):
                    _count(report, True)
                    report.info(
                        f"{verb}add {user.username} -> "
                        f"{TRIBE_AUTH_PREFIX}{tribe.name}"
                    )
                continue
            group = auth.get(tribe.pk)
            if group is not None:
                _ensure(user, group, tribe.pk in active, report, apply, verb)


def _active_tribe_ids(user, moved_ids, target) -> dict:
    """Tribes the pilot will hold an active membership in after the move."""
    tribes: dict = {}
    rows = TribeGroupMembership.objects.filter(
        user=user, status=TribeGroupMembership.STATUS_ACTIVE
    ).values_list("tribe_group_id", "tribe_group__tribe_id")
    for group_id, tribe_id in rows:
        if group_id in moved_ids:
            tribes["target"] = True
            if target.pk is not None:
                tribes[target.pk] = True
        else:
            tribes[tribe_id] = True
    return tribes


def _ensure(user, group, wants, report, apply, verb) -> None:
    has = user.groups.filter(pk=group.pk).exists()
    if wants == has:
        return
    action = "add" if wants else "remove"
    arrow = "->" if wants else "<-"
    if not apply:
        _count(report, wants)
        report.info(f"{verb}{action} {user.username} {arrow} {group.name}")
        return
    try:
        # A Discord failure aborts this one change and nothing else.
        with transaction.atomic():
            if wants:
                user.groups.add(group)
            else:
                user.groups.remove(group)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "move_tribe_groups: %s %s %s failed", action, user.pk, group.name
        )
        report.fail(f"{action} {user.username} {arrow} {group.name}")
        return
    _count(report, wants)
    report.info(f"{action} {user.username} {arrow} {group.name}")


def _count(report, added: bool) -> None:
    if added:
        report.role_adds += 1
    else:
        report.role_removes += 1


# ── Archive ─────────────────────────────────────────────────────────────


def _archive_if_empty(tribe, moved, report, apply, verb) -> None:
    moved_ids = {group.pk for group in moved}
    left = TribeGroup.objects.filter(tribe=tribe).exclude(pk__in=moved_ids)
    if left.exists() or not tribe.is_active:
        return
    offers = TribeChiefVolunteer.objects.filter(
        tribe=tribe,
        tribe_group__isnull=True,
        status=TribeChiefVolunteer.STATUS_PENDING,
    )
    report.info(
        f"{verb}archive {tribe.name} (no groups left), clear its chief and "
        f"close {offers.count()} pending tribe-chief offer(s); its auth "
        "group and Discord role stay"
    )
    if not apply:
        return
    offers.update(
        status=TribeChiefVolunteer.STATUS_CLOSED, decided_at=timezone.now()
    )
    tribe.is_active = False
    tribe.chief = None
    tribe.save(update_fields=["is_active", "chief", "updated_at"])


def _chief_membership_note(target, chief, groups, report) -> None:
    """The hourly chief task makes the tribe chief a member of each group."""
    chief_id = target.chief_id or (chief.pk if chief else None)
    if not chief_id:
        return
    missing = [
        group.code
        for group in groups
        if group.is_active
        and not TribeGroupMembership.objects.filter(
            tribe_group=group,
            user_id=chief_id,
            status=TribeGroupMembership.STATUS_ACTIVE,
        ).exists()
    ]
    if missing:
        report.info(
            "note: the hourly chief task will make the tribe chief an "
            f"active member of {', '.join(missing)}"
        )
