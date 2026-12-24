"""Who leads a tribe or group, and filling a seat that has no chief.

A tribe has one chief. A group has any number (tribes.models.
TribeGroupChief), each shown with their own timezone, and every one leads
it. ``TribeGroup.chief_target`` is how many it wants: while it has fewer, the
missing ones show as open seats and members see "Looking for chiefs". A group with no seat filled is led by its tribe chief, as interim chief. A tribe
without a chief, and any chiefless group in it, is led by the alliance
executor (settings.ALLIANCE_EXECUTOR_CHARACTER_ID), also as interim. Pages
show Help wanted whenever the chief shown is interim.

An interim chief acts as chief: applications notify them, they manage
membership, and help tickets and reminders ping them
(tribes.helpers.permissions, groups.helpers.feature_access).

Pilots volunteer for an open seat; the executor gets a DM and appoints one
(or says not now), from the DM or the website. A group seat takes offers
only from its members of CHIEF_MIN_MEMBER_DAYS or more; the tribe chief
(and structure managers) can seat any member directly, skipping that rule.
A volunteer can withdraw a waiting offer.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from app.links import site_url
from eveonline.models import EveCharacter
from groups.helpers.feature_access import can_use_feature
from notifications.service import notify_user
from notifications.types.tribes import TRIBE_CHIEF_VOLUNTEERED_KEY
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)

logger = logging.getLogger(__name__)


class ChiefVolunteerError(Exception):
    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class ActingChief:
    """The pilot shown as chief, and whether they only stand in.

    ``users`` is everyone who leads the seat: every seated group chief, or
    the one stand-in. ``user`` is the first of them.
    """

    user: object | None
    is_interim: bool
    users: tuple = field(default=())


def group_seats(tribe_group: TribeGroup) -> list[TribeGroupChief]:
    """The group's chiefs, longest seated first (uses a prefetch)."""
    return sorted(tribe_group.chief_seats.all(), key=lambda seat: seat.pk)


def open_seat_count(tribe_group: TribeGroup) -> int:
    """How many chiefs the group still wants."""
    return max(0, tribe_group.chief_target - len(group_seats(tribe_group)))


def group_chief_ids(tribe_group: TribeGroup) -> set[int]:
    return {seat.user_id for seat in group_seats(tribe_group)}


def executor_user():
    """The site user who owns the executor character, or None."""
    character_id = getattr(settings, "ALLIANCE_EXECUTOR_CHARACTER_ID", 0)
    if not character_id:
        return None
    character = (
        EveCharacter.objects.select_related(
            "user__eveplayer__primary_character",
            "token__user__eveplayer__primary_character",
        )
        .filter(character_id=character_id)
        .first()
    )
    if character is None:
        return None
    if character.user_id:
        return character.user
    token = character.token
    return token.user if token and token.user_id else None


class ChiefResolver:
    """Resolves acting chiefs, looking the executor up at most once."""

    def __init__(self):
        self._executor_loaded = False
        self._executor = None

    @property
    def executor(self):
        if not self._executor_loaded:
            self._executor = executor_user()
            self._executor_loaded = True
        return self._executor

    def for_tribe(self, tribe: Tribe) -> ActingChief:
        if tribe.chief_id:
            return ActingChief(tribe.chief, False, (tribe.chief,))
        executor = self.executor
        return ActingChief(executor, True, (executor,) if executor else ())

    def for_group(self, tribe_group: TribeGroup) -> ActingChief:
        seats = group_seats(tribe_group)
        if seats:
            users = tuple(seat.user for seat in seats)
            return ActingChief(users[0], False, users)
        stand_in = self.for_tribe(tribe_group.tribe).user
        return ActingChief(stand_in, True, (stand_in,) if stand_in else ())


def user_is_executor(user, resolver: ChiefResolver | None = None) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    executor = (resolver or ChiefResolver()).executor
    return executor is not None and executor.pk == user.pk


def seat_is_open(tribe: Tribe, tribe_group: TribeGroup | None) -> bool:
    """A group has an open seat while it has fewer chiefs than its target."""
    if tribe_group is not None:
        # Counted fresh: callers hold the group's row lock.
        seated = TribeGroupChief.objects.filter(
            tribe_group=tribe_group
        ).count()
        return seated < tribe_group.chief_target
    return not tribe.chief_id


def seat_name(offer: TribeChiefVolunteer) -> str:
    return offer.tribe_group.name if offer.tribe_group_id else offer.tribe.name


def seat_page_url(tribe: Tribe, tribe_group: TribeGroup | None) -> str:
    """Where the executor reviews a seat's volunteers."""
    if tribe_group is not None:
        return site_url(
            f"/alliance/tribes/{tribe.pk}/{tribe_group.pk}/#chief-volunteers"
        )
    return site_url(f"/alliance/tribes/{tribe.pk}/#chief-volunteers")


def display_name(user) -> str:
    if user is None:
        return "A pilot"
    player = getattr(user, "eveplayer", None)
    primary = getattr(player, "primary_character", None) if player else None
    if primary and primary.character_name:
        return primary.character_name
    return user.username


def pending_volunteers(tribe: Tribe, tribe_group: TribeGroup | None):
    """The open offers to lead a tribe or group."""
    return (
        TribeChiefVolunteer.objects.filter(
            tribe=tribe,
            tribe_group=tribe_group,
            status=TribeChiefVolunteer.STATUS_PENDING,
        )
        .select_related("user__eveplayer__primary_character")
        .order_by("created_at")
    )


def has_pending_offer(user, tribe: Tribe, tribe_group) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return TribeChiefVolunteer.objects.filter(
        tribe=tribe,
        tribe_group=tribe_group,
        user_id=user.pk,
        status=TribeChiefVolunteer.STATUS_PENDING,
    ).exists()


# Days a pilot must be an active member of a group before volunteering to
# lead it. The tribe chief and structure managers can seat anyone sooner.
CHIEF_MIN_MEMBER_DAYS = 30


def member_since(user, tribe_group: TribeGroup) -> datetime | None:
    """When ``user``'s active membership of the group began, or None."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    row = (
        TribeGroupMembership.objects.filter(
            user_id=user.pk,
            tribe_group=tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        .values_list("approved_at", "created_at")
        .first()
    )
    if row is None:
        return None
    approved_at, created_at = row
    return approved_at or created_at


def volunteer_from(user, tribe_group: TribeGroup) -> datetime | None:
    """When a member may first volunteer for the group; None for non-members."""
    since = member_since(user, tribe_group)
    if since is None:
        return None
    return since + timedelta(days=CHIEF_MIN_MEMBER_DAYS)


def may_volunteer(user, tribe: Tribe, tribe_group: TribeGroup | None) -> bool:
    """Whether ``user`` may offer to lead the seat: the right to apply, and
    for a group seat CHIEF_MIN_MEMBER_DAYS as an active member."""
    if tribe_group is None:
        return can_use_feature(user, "tribes.apply", tribe=tribe)
    if not can_use_feature(user, "tribes.apply", tribe_group=tribe_group):
        return False
    eligible = volunteer_from(user, tribe_group)
    return eligible is not None and eligible <= timezone.now()


def _refuse_volunteer(user, tribe_group: TribeGroup | None):
    """The reason ``user`` may not volunteer, as an error."""
    if tribe_group is None:
        return ChiefVolunteerError(
            "Only pilots who can join this group can volunteer to lead it.",
            status_code=403,
        )
    eligible = volunteer_from(user, tribe_group)
    if eligible is None:
        return ChiefVolunteerError(
            f"Only members of {tribe_group.name} can volunteer to lead it.",
            status_code=403,
        )
    if eligible > timezone.now():
        return ChiefVolunteerError(
            f"Chiefs need {CHIEF_MIN_MEMBER_DAYS} days in {tribe_group.name}. "
            f"You can volunteer from {eligible.day} {eligible:%b %Y}.",
            status_code=403,
        )
    return ChiefVolunteerError(
        "Only pilots who can join this group can volunteer to lead it.",
        status_code=403,
    )


def can_seat_group_chief(by, tribe_group: TribeGroup) -> bool:
    """The group's tribe chief, or a structure manager, seats chiefs directly."""
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.structure import can_manage_structure

    if by is None or not getattr(by, "is_authenticated", False):
        return False
    if tribe_group.tribe.chief_id and tribe_group.tribe.chief_id == by.pk:
        return True
    return can_manage_structure(by)


def volunteer(
    user,
    tribe: Tribe,
    tribe_group: TribeGroup | None,
    note: str = "",
) -> TribeChiefVolunteer:
    """Offer to lead an open seat; DMs the executor."""
    note = (note or "").strip()
    if len(note) > TribeChiefVolunteer.NOTE_MAX_LENGTH:
        raise ChiefVolunteerError(
            f"Keep the note under {TribeChiefVolunteer.NOTE_MAX_LENGTH} "
            "characters."
        )
    if not tribe.is_active or (
        tribe_group is not None and not tribe_group.is_active
    ):
        raise ChiefVolunteerError("That group isn't active.", status_code=404)
    if not may_volunteer(user, tribe, tribe_group):
        raise _refuse_volunteer(user, tribe_group)
    if tribe_group is not None and user.pk in group_chief_ids(tribe_group):
        raise ChiefVolunteerError("You're already a chief of this group.")
    if not seat_is_open(tribe, tribe_group):
        raise ChiefVolunteerError(
            "This seat already has a chief."
            if tribe_group is None
            else f"{tribe_group.name} isn't looking for more chiefs."
        )
    executor = executor_user()
    if executor is None:
        raise ChiefVolunteerError(
            "No executor is set up to review volunteers.", status_code=503
        )
    if has_pending_offer(user, tribe, tribe_group):
        raise ChiefVolunteerError("You've already volunteered for this.")

    with transaction.atomic():
        offer = TribeChiefVolunteer.objects.create(
            tribe=tribe,
            tribe_group=tribe_group,
            user=user,
            note=note,
        )
        transaction.on_commit(lambda: _notify_executor(offer, executor))
    return offer


def volunteered_delivery_key(offer: TribeChiefVolunteer) -> str:
    """The notify idempotency key; the service appends ``:u<user id>``."""
    return f"tribes.chief_volunteered:{offer.pk}"


def _notify_executor(offer: TribeChiefVolunteer, executor) -> None:
    tribe = offer.tribe
    tribe_group = offer.tribe_group
    interim = executor
    if tribe_group is not None:
        acting = ChiefResolver().for_group(tribe_group)
        # Another chief isn't standing in; they lead already.
        interim = acting.user if acting.is_interim else None
    try:
        notify_user(
            executor,
            TRIBE_CHIEF_VOLUNTEERED_KEY,
            {
                "volunteer_id": offer.pk,
                "pilot": display_name(offer.user),
                "seat_name": seat_name(offer),
                "tribe_name": tribe.name,
                "is_tribe_seat": tribe_group is None,
                "interim": display_name(interim) if interim else "",
                "note": offer.note,
                "url": seat_page_url(tribe, tribe_group),
            },
            idempotency_key=volunteered_delivery_key(offer),
        )
    except Exception:  # pylint: disable=broad-except
        logger.warning(
            "Failed to queue chief volunteer notification %s",
            offer.pk,
            exc_info=True,
        )


def _require_executor(user) -> None:
    if not user_is_executor(user):
        raise ChiefVolunteerError(
            "Only the alliance executor appoints chiefs.", status_code=403
        )


def _require_pending(offer: TribeChiefVolunteer) -> None:
    if offer.status != TribeChiefVolunteer.STATUS_PENDING:
        raise ChiefVolunteerError("That offer was already answered.")


def _lock_pending(offer: TribeChiefVolunteer) -> None:
    """Lock the offer row and check it's still waiting (inside atomic)."""
    status = (
        TribeChiefVolunteer.objects.select_for_update()
        .values_list("status", flat=True)
        .get(pk=offer.pk)
    )
    offer.status = status
    _require_pending(offer)


def _activate_membership(user, tribe_group: TribeGroup, by) -> None:
    """A new group chief is an active member, like tribe chiefs are."""
    now = timezone.now()
    membership, created = TribeGroupMembership.objects.get_or_create(
        user=user,
        tribe_group=tribe_group,
        defaults={
            "status": TribeGroupMembership.STATUS_ACTIVE,
            "approved_at": now,
            "approved_by": by,
        },
    )
    if created or membership.status == TribeGroupMembership.STATUS_ACTIVE:
        return
    membership.status = TribeGroupMembership.STATUS_ACTIVE
    membership.approved_at = now
    membership.approved_by = by
    membership.left_at = None
    membership.removed_by = None
    membership.history_changed_by = by
    membership.history_inactive_reason = ""
    membership.save()


def appoint(offer: TribeChiefVolunteer, by) -> TribeChiefVolunteer:
    """Make the volunteer chief; close the seat's other open offers."""
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.chief_membership import (
        ensure_tribe_chiefs_have_group_memberships,
    )

    _require_executor(by)
    now = timezone.now()
    with transaction.atomic():
        # Lock the offer and the seat so a double click (the DM button and
        # the website) can't appoint two chiefs.
        _lock_pending(offer)
        tribe = Tribe.objects.select_for_update().get(pk=offer.tribe_id)
        tribe_group = (
            TribeGroup.objects.select_for_update().get(pk=offer.tribe_group_id)
            if offer.tribe_group_id
            else None
        )
        if not seat_is_open(tribe, tribe_group):
            raise ChiefVolunteerError("This seat already has a chief.")
        if tribe_group is not None:
            if offer.user_id in group_chief_ids(tribe_group):
                raise ChiefVolunteerError(
                    "They're already a chief of this group."
                )
            TribeGroupChief.objects.create(
                tribe_group=tribe_group, user=offer.user
            )
            _activate_membership(offer.user, tribe_group, by)
        else:
            tribe.chief = offer.user
            tribe.save(update_fields=["chief", "updated_at"])
        offer.status = TribeChiefVolunteer.STATUS_APPOINTED
        offer.decided_at = now
        offer.decided_by = by
        offer.save(update_fields=["status", "decided_at", "decided_by"])
        _queue_dm_update(offer)
        _close_answered_offers(tribe, tribe_group, offer.user, by, now)
    if tribe_group is None:
        # The chief is saved; group memberships follow. A failed Discord
        # role sync here is retried by the scheduled membership task.
        try:
            ensure_tribe_chiefs_have_group_memberships()
        except Exception:  # pylint: disable=broad-except
            logger.warning(
                "Group memberships for new tribe chief %s failed",
                offer.user_id,
                exc_info=True,
            )
    offer.tribe = tribe
    offer.tribe_group = tribe_group
    return offer


def _set_group_chief(by, tribe_group: TribeGroup, user, replaces) -> bool:
    """Add ``user`` as a chief, in place of ``replaces`` when given; no
    ``user`` just removes ``replaces``. Returns whether anything changed."""
    seats = TribeGroupChief.objects.filter(tribe_group=tribe_group)
    if replaces is not None:
        if user is not None and user.pk == replaces.pk:
            return False
        if not seats.filter(user=replaces).exists():
            raise ChiefVolunteerError(
                f"{display_name(replaces)} isn't a chief of "
                f"{tribe_group.name}."
            )
    elif user is None:
        raise ChiefVolunteerError("Say which chief to remove.")
    if user is not None and seats.filter(user=user).exists():
        if replaces is None:
            return False
        raise ChiefVolunteerError("They're already a chief of this group.")
    if replaces is not None:
        seats.filter(user=replaces).delete()
    if user is not None:
        TribeGroupChief.objects.create(tribe_group=tribe_group, user=user)
        _activate_membership(user, tribe_group, by)
    return True


def _close_answered_offers(tribe, tribe_group, user, by, now) -> None:
    """Close the offers a new chief answers: their own, and everyone's once
    no seat is open."""
    still_open = seat_is_open(tribe, tribe_group)
    offers = [
        offer
        for offer in pending_volunteers(tribe, tribe_group)
        if not still_open or offer.user_id == user.pk
    ]
    _close_offers(offers, by, now)
    for offer in offers:
        _queue_dm_update(offer)


def set_chief(
    by,
    tribe: Tribe,
    tribe_group: TribeGroup | None,
    user,
    replaces=None,
) -> object | None:
    """Override: put ``user`` in the seat, or empty it (None).

    Needs ``tribes.structure.manage`` (superusers always). The tribe chief
    may also add, swap or remove a group's chiefs in their tribe, with one
    of the group's active members, whatever their time in the group.

    A group takes any number of chiefs: ``user`` is added, in place of the
    chief ``replaces`` when given. Without a ``user``, ``replaces`` is
    removed.

    Unlike ``appoint`` this works on a filled seat and needs no volunteer.
    The old chief keeps their group memberships. Waiting offers are closed
    when the seat is filled, as an appointment does.
    """
    # pylint: disable-next=import-outside-toplevel
    from audit.helpers import record_audit

    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.chief_membership import (
        ensure_tribe_chiefs_have_group_memberships,
    )

    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.structure import can_manage_structure

    if not can_manage_structure(by):
        if tribe_group is None or not can_seat_group_chief(by, tribe_group):
            raise ChiefVolunteerError(
                "You can't change this chief.", status_code=403
            )
        if user is not None and member_since(user, tribe_group) is None:
            raise ChiefVolunteerError(
                f"Only members of {tribe_group.name} can be its chief."
            )
    now = timezone.now()
    with transaction.atomic():
        tribe = Tribe.objects.select_for_update().get(pk=tribe.pk)
        if tribe_group is not None:
            tribe_group = TribeGroup.objects.select_for_update().get(
                pk=tribe_group.pk
            )
            old = replaces
            changed = _set_group_chief(by, tribe_group, user, replaces)
            label = tribe_group.name
        else:
            old = tribe.chief
            changed = (old.pk if old else None) != (user.pk if user else None)
            if changed:
                tribe.chief = user
                tribe.save(update_fields=["chief", "updated_at"])
            label = tribe.name
        if not changed:
            return user
        if user is not None:
            _close_answered_offers(tribe, tribe_group, user, by, now)
        before = display_name(old) if old else "nobody"
        after = display_name(user) if user else "nobody"
        record_audit(
            by,
            f"Chief of {label}: {before} -> {after}",
            screen="tribe_group_settings" if tribe_group else "tribes",
            tribe_group_id=tribe_group.pk if tribe_group else None,
        )
    if tribe_group is None and user is not None:
        try:
            ensure_tribe_chiefs_have_group_memberships()
        except Exception:  # pylint: disable=broad-except
            logger.warning(
                "Group memberships for new tribe chief %s failed",
                user.pk,
                exc_info=True,
            )
    return user


CHIEF_TARGET_MAX = 20


def set_chief_target(by, tribe_group: TribeGroup, target: int) -> TribeGroup:
    """How many chiefs the group wants. Lowering it so no seat is open
    closes the waiting offers, as filling the last seat does. Raising it
    opens seats; the chiefs a group has always stay."""
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.config_log import log_change

    if not can_seat_group_chief(by, tribe_group):
        raise ChiefVolunteerError(
            "You can't change how many chiefs this group wants.",
            status_code=403,
        )
    if not 0 <= target <= CHIEF_TARGET_MAX:
        raise ChiefVolunteerError(
            f"Pick a number from 0 to {CHIEF_TARGET_MAX}."
        )
    with transaction.atomic():
        tribe_group = (
            TribeGroup.objects.select_for_update()
            .select_related("tribe")
            .get(pk=tribe_group.pk)
        )
        before = tribe_group.chief_target
        if before != target:
            tribe_group.chief_target = target
            tribe_group.save(update_fields=["chief_target"])
            log_change(
                by,
                "chief_target",
                f"Chiefs wanted in {tribe_group.name}: {before} -> {target}",
                group=tribe_group,
                before={"chief_target": before},
                after={"chief_target": target},
            )
            if not seat_is_open(tribe_group.tribe, tribe_group):
                offers = list(
                    pending_volunteers(tribe_group.tribe, tribe_group)
                )
                _close_offers(offers, by, timezone.now())
                for offer in offers:
                    _queue_dm_update(offer)
    return tribe_group


def decline(offer: TribeChiefVolunteer, by) -> TribeChiefVolunteer:
    """Not now: the seat stays open."""
    _require_executor(by)
    with transaction.atomic():
        _lock_pending(offer)
        offer.status = TribeChiefVolunteer.STATUS_DECLINED
        offer.decided_at = timezone.now()
        offer.decided_by = by
        offer.save(update_fields=["status", "decided_at", "decided_by"])
        _queue_dm_update(offer)
    return offer


def withdraw(offer: TribeChiefVolunteer, by) -> TribeChiefVolunteer:
    """The volunteer takes back a waiting offer; the executor's DM says so."""
    if by is None or offer.user_id != by.pk:
        raise ChiefVolunteerError(
            "Only the pilot who volunteered can withdraw.", status_code=403
        )
    with transaction.atomic():
        _lock_pending(offer)
        offer.status = TribeChiefVolunteer.STATUS_CLOSED
        offer.decided_at = timezone.now()
        offer.decided_by = by
        offer.save(update_fields=["status", "decided_at", "decided_by"])
        _queue_dm_update(offer)
    return offer


def _close_offers(offers: list, by, now) -> None:
    """Close the offers a filled seat answers. The closer's own offer is
    closed with no decided_by, so it never reads as withdrawn."""
    own = {o.pk for o in offers if by is not None and o.user_id == by.pk}
    TribeChiefVolunteer.objects.filter(
        pk__in=[o.pk for o in offers if o.pk not in own]
    ).update(
        status=TribeChiefVolunteer.STATUS_CLOSED, decided_at=now, decided_by=by
    )
    TribeChiefVolunteer.objects.filter(pk__in=own).update(
        status=TribeChiefVolunteer.STATUS_CLOSED,
        decided_at=now,
        decided_by=None,
    )
    for offer in offers:
        offer.status = TribeChiefVolunteer.STATUS_CLOSED
        offer.decided_at = now
        offer.decided_by = None if offer.pk in own else by


def was_withdrawn(offer: TribeChiefVolunteer) -> bool:
    """A closed offer the volunteer closed themselves."""
    return (
        offer.status == TribeChiefVolunteer.STATUS_CLOSED
        and offer.decided_by_id is not None
        and offer.decided_by_id == offer.user_id
    )


def _queue_dm_update(offer: TribeChiefVolunteer) -> None:
    """Edit the executor's DM once the offer is answered."""
    # pylint: disable-next=import-outside-toplevel
    from discord.outbox import on_commit_enqueue

    # pylint: disable-next=import-outside-toplevel
    from tribes.tasks import update_chief_volunteer_dm

    on_commit_enqueue(
        update_chief_volunteer_dm,
        args=(offer.pk,),
        context=f"chief volunteer {offer.pk}",
    )


def answered_dm(offer: TribeChiefVolunteer) -> dict:
    """Title and text the executor's DM is edited to."""
    pilot = display_name(offer.user)
    seat = seat_name(offer)
    if offer.status == TribeChiefVolunteer.STATUS_APPOINTED:
        return {
            "title": f"{pilot} is now chief of {seat}",
            "description": "Appointed.",
            "colored": True,
        }
    if was_withdrawn(offer):
        return {
            "title": f"Withdrawn: {pilot} for {seat}",
            "description": "They withdrew their offer. The seat stays open.",
        }
    if offer.status == TribeChiefVolunteer.STATUS_CLOSED:
        if offer.tribe_group_id:
            return {
                "title": f"{seat} isn't looking for a chief now",
                "description": f"{pilot}'s offer was closed.",
            }
        return {
            "title": f"{seat} has a chief now",
            "description": f"{pilot}'s offer was closed.",
        }
    return {
        "title": f"Not now: {pilot} for {seat}",
        "description": "The seat stays open.",
    }
