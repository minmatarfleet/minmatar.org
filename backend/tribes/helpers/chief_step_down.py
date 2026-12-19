"""A chief steps down from their seat, and may name who should follow.

Stepping down empties the seat at once (the group or tribe is led by its
interim chief until someone is appointed), like the superuser's "empty
seat". Naming a successor does not seat them: it adds a *pending offer*
for the seat, marked as nominated by the chief, to the executor's list. The
executor appoints it with the existing flow (``chiefs.appoint``), or a
structure manager seats anyone directly (``chiefs.set_chief``). A chief
can never appoint a successor.
"""

from __future__ import annotations

from django.db import transaction

from tribes.helpers.chiefs import (
    ChiefVolunteerError,
    _notify_executor,
    display_name,
    executor_user,
    has_pending_offer,
    member_since,
)
from tribes.helpers.config_log import log_change
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupChief,
)


def _seat_for_group(user, tribe_group: TribeGroup, region):
    seats = TribeGroupChief.objects.select_for_update().filter(
        tribe_group=tribe_group, user=user
    )
    if region:
        seats = seats.filter(region=region)
    return seats.first()


def step_down(
    user,
    tribe: Tribe,
    tribe_group: TribeGroup | None,
    *,
    successor=None,
    region: str | None = None,
) -> TribeChiefVolunteer | None:
    """Empty the seat ``user`` holds; return the nomination, if any."""
    executor = executor_user()
    if successor is not None and executor is None:
        raise ChiefVolunteerError(
            "No executor is set up to review a successor.", status_code=503
        )
    with transaction.atomic():
        if tribe_group is not None:
            tribe_group = TribeGroup.objects.select_for_update().get(
                pk=tribe_group.pk
            )
            seat = _seat_for_group(user, tribe_group, region)
            if seat is None:
                raise ChiefVolunteerError(
                    "You don't hold a chief seat in this group.",
                    status_code=403,
                )
            seat_region = seat.region
            label = f"{tribe_group.tribe.name} / {tribe_group.name}"
        else:
            tribe = Tribe.objects.select_for_update().get(pk=tribe.pk)
            if tribe.chief_id != user.pk:
                raise ChiefVolunteerError(
                    "You aren't this tribe's chief.", status_code=403
                )
            seat_region = ""
            label = tribe.name
        offer = None
        if successor is not None:
            offer = _nominate(user, successor, tribe, tribe_group, seat_region)
        if tribe_group is not None:
            seat.delete()
        else:
            tribe.chief = None
            tribe.save(update_fields=["chief", "updated_at"])
        named = display_name(successor) if successor else "nobody"
        log_change(
            user,
            "step_down",
            f"{display_name(user)} stepped down from {label}; "
            f"successor named: {named}",
            tribe=tribe,
            group=tribe_group,
            after={"successor_user_id": successor.pk if successor else None},
        )
        if offer is not None:
            transaction.on_commit(lambda: _notify_executor(offer, executor))
    return offer


def _nominate(
    chief, successor, tribe: Tribe, tribe_group: TribeGroup | None, region
) -> TribeChiefVolunteer | None:
    """The pending offer for ``successor``, or an error when they can't hold
    the seat. An offer they already have is kept as it is."""
    if successor.pk == chief.pk:
        raise ChiefVolunteerError("Name someone other than yourself.")
    if tribe_group is not None:
        if member_since(successor, tribe_group) is None:
            raise ChiefVolunteerError(
                f"Only members of {tribe_group.name} can be its chief."
            )
        if TribeGroupChief.objects.filter(
            tribe_group=tribe_group, user=successor
        ).exists():
            raise ChiefVolunteerError("They already hold a seat here.")
    elif not _is_tribe_member(successor, tribe):
        raise ChiefVolunteerError(
            f"Only members of {tribe.name} can be its chief."
        )
    if has_pending_offer(successor, tribe, tribe_group):
        return None
    return TribeChiefVolunteer.objects.create(
        tribe=tribe,
        tribe_group=tribe_group,
        region=region,
        user=successor,
        nominated_by=chief,
        note=f"Named by {display_name(chief)} on stepping down."[
            : TribeChiefVolunteer.NOTE_MAX_LENGTH
        ],
    )


def _is_tribe_member(user, tribe: Tribe) -> bool:
    # pylint: disable-next=import-outside-toplevel
    from tribes.models import TribeGroupMembership

    return TribeGroupMembership.objects.filter(
        user=user,
        tribe_group__tribe=tribe,
        status=TribeGroupMembership.STATUS_ACTIVE,
    ).exists()


__all__ = ["step_down"]
