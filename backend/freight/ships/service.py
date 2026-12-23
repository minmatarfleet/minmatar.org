"""Booking, offering and running ship hauls.

Every change that holds room takes the lock on the one FreightSettings row
first, so two pilots can't both take the last room. Discord and
notifications go out after the commit, from workers.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Min
from django.utils import timezone

from eveonline.character_sync import (
    CONTRACT_ITEMS,
    CONTRACTS,
    SECTIONS_BY_NAME,
    has_scopes,
    mark_due,
)
from eveonline.models import EveCharacter
from freight.models import (
    FreightSettings,
    ShipBooking,
    ShipBookingItem,
    ShipHauler,
    ShipHaulWait,
    ShipRun,
)
from freight.ships import messages, rules

# A run is offered for the next weeks, not for some day next year.
FURTHEST_AHEAD = timedelta(days=60)
# Moving the day also moves when a haul is late.
FURTHEST_LOADED = timedelta(days=14)

Booking = ShipBooking.Status
Run = ShipRun.Status
Hauler = ShipHauler.Status


class ShipsError(Exception):
    """Something a pilot can fix, in words for the page."""


# Pilots


@transaction.atomic
def book(user, run_id: int, item_ids: list[int]) -> list[ShipBooking]:
    """Book ships on a run: one booking for each character that owns some,
    because each character sends its own contract."""
    settings = rules.locked_settings()
    run = next((row for row in rules.open_runs() if row.pk == run_id), None)
    if run is None:
        raise ShipsError("This run no longer takes bookings.")
    if run.hauler.user_id == user.pk:
        raise ShipsError("This is your own run.")
    wanted = set(item_ids)
    ships = [
        ship
        for ship in rules.pilot_ships(user, settings, wanted)
        if ship.location_id == run.origin_id
    ]
    if not wanted or {ship.item_id for ship in ships} != wanted:
        raise ShipsError("Some of these ships moved. Pick them again.")
    value = sum(ship.value for ship in ships)
    load = rules.loads([run.pk]).get(run.pk, rules.Load())
    if value > rules.program_room(settings):
        raise ShipsError("There's no room for these ships right now.")
    if (
        load.value + value > rules.hauler_limit(run.hauler, settings)
        or load.m3 + sum(ship.m3 for ship in ships) > run.bay_m3
    ):
        raise ShipsError("This hauler has no room for these ships.")
    by_character: dict[int, list[rules.Ship]] = defaultdict(list)
    for ship in ships:
        by_character[ship.character_pk].append(ship)
    bookings = []
    for character_pk, theirs in by_character.items():
        booking = ShipBooking.objects.create(
            run=run,
            pilot=user,
            character_id=character_pk,
            fee=sum(ship.fee for ship in theirs),
            value=sum(ship.value for ship in theirs),
            m3=sum(ship.m3 for ship in theirs),
        )
        ShipBookingItem.objects.bulk_create(
            ShipBookingItem(
                booking=booking,
                item_id=ship.item_id,
                type_id=ship.type_id,
                name=ship.name,
                value=ship.value,
                m3=ship.m3,
                fee=ship.fee,
            )
            for ship in theirs
        )
        bookings.append(booking)
        messages.tell_booked(booking)
    # Its next contracts read may be hours away; from here on it is minutes.
    mark_due([run.character_id], [CONTRACTS, CONTRACT_ITEMS])
    ShipHaulWait.objects.filter(user=user).filter(origin__isnull=True).delete()
    ShipHaulWait.objects.filter(
        user=user, origin=run.origin, destination=run.destination
    ).delete()
    return bookings


def _finish(booking: ShipBooking, status: str) -> None:
    booking.status = status
    booking.finished_at = timezone.now()
    booking.save(update_fields=["status", "finished_at"])


@transaction.atomic
def cancel_booking(user, booking_id: int) -> ShipBooking:
    rules.locked_settings()
    booking = _booking(booking_id, pilot=user)
    if booking.status not in (Booking.BOOKED, Booking.SENT):
        raise ShipsError("The hauler has your ships already.")
    if booking.status == Booking.SENT:
        messages.tell_pilot_cancelled(booking)
    _finish(booking, Booking.CANCELLED)
    return booking


def _booking(booking_id: int, **owner) -> ShipBooking:
    booking = (
        ShipBooking.objects.select_related(
            "run__hauler__user",
            "run__character",
            "run__origin",
            "run__destination",
            "pilot",
            "character",
        )
        .filter(pk=booking_id, **owner)
        .first()
    )
    if booking is None:
        raise ShipsError("This booking is gone.")
    return booking


@transaction.atomic
def ask_for_help(user, booking_id: int) -> ShipBooking:
    """Opens a help ticket with everything about the booking in it."""
    rules.locked_settings()
    booking = _booking(booking_id, pilot=user)
    if booking.help_asked_at is None:
        booking.help_asked_at = timezone.now()
        booking.save(update_fields=["help_asked_at"])
    if booking.ticket_message_id is None:
        messages.open_ticket(booking)
    return booking


@transaction.atomic
def wait_for(
    user, origin_id: int | None = None, destination_id: int | None = None
) -> ShipHaulWait:
    """Tell the pilot when someone hauls this route, or when there is room
    again (no route)."""
    rules.locked_settings()
    if (origin_id is None) != (destination_id is None) or (
        origin_id is not None and not rules.is_route(origin_id, destination_id)
    ):
        raise ShipsError("Ships don't move on this route.")
    wait, _ = ShipHaulWait.objects.get_or_create(
        user=user, origin_id=origin_id, destination_id=destination_id
    )
    return wait


# Haulers


def live_run(user) -> ShipRun | None:
    return (
        ShipRun.objects.filter(hauler__user=user, status__in=ShipRun.LIVE)
        .select_related("hauler__user", "character", "origin", "destination")
        .first()
    )


def _check_day(leaves_on: date) -> None:
    if leaves_on <= rules.today():
        raise ShipsError("Pick a day after today, so pilots can send ships.")
    if leaves_on > rules.today() + FURTHEST_AHEAD:
        raise ShipsError("Pick a day in the next two months.")


def can_read_contracts(character: EveCharacter) -> bool:
    """The site follows a run by the hauler character's own contracts."""
    return bool(has_scopes(character, SECTIONS_BY_NAME[CONTRACTS]))


@transaction.atomic
def offer_run(
    user,
    character_id: int,
    type_id: int,
    origin_id: int,
    destination_id: int,
    leaves_on: date,
) -> ShipRun:
    rules.locked_settings()
    if live_run(user) is not None:
        raise ShipsError("Finish or cancel your other run first.")
    capital = next(
        (
            capital
            for capital in rules.pilot_capitals(user)
            if capital.character_id == character_id
            and capital.type_id == type_id
        ),
        None,
    )
    if capital is None:
        raise ShipsError("We can't see this capital on your characters.")
    if not rules.is_route(origin_id, destination_id):
        raise ShipsError("Ships don't move on this route.")
    _check_day(leaves_on)
    character = EveCharacter.objects.get(pk=capital.character_pk)
    if not can_read_contracts(character):
        raise ShipsError("Give this character contract access first.")
    hauler, _ = ShipHauler.objects.get_or_create(user=user)
    if hauler.status in (Hauler.DECLINED, Hauler.REMOVED):
        hauler.status = Hauler.CHECKING
        hauler.save(update_fields=["status"])
    approved = hauler.status == Hauler.APPROVED
    run = ShipRun.objects.create(
        hauler=hauler,
        character=character,
        ship_type_id=capital.type_id,
        ship_name=capital.name,
        bay_m3=capital.bay_m3,
        origin_id=origin_id,
        destination_id=destination_id,
        leaves_on=leaves_on,
        status=Run.OPEN if approved else Run.CHECKING,
    )
    if approved:
        tell_waiting_route(run)
    else:
        messages.tell_managers(run)
    return run


def tell_waiting_route(run: ShipRun) -> None:
    """Pilots who asked about this route hear of the run, once."""
    waits = ShipHaulWait.objects.filter(
        origin_id=run.origin_id, destination_id=run.destination_id
    ).exclude(user_id=run.hauler.user_id)
    users = [wait.user for wait in waits.select_related("user")]
    messages.tell_route_open(
        run, [user for user in users if rules.can_see_ships(user)]
    )
    waits.delete()


def _own_run(user) -> ShipRun:
    run = live_run(user)
    if run is None:
        raise ShipsError("This run is over.")
    return run


def _held(run: ShipRun) -> list[ShipBooking]:
    return list(
        run.bookings.filter(status__in=ShipBooking.HOLDING).select_related(
            "pilot", "character"
        )
    )


@transaction.atomic
def change_day(user, leaves_on: date) -> ShipRun:
    rules.locked_settings()
    run = _own_run(user)
    if run.status == Run.ARRIVED:
        raise ShipsError("This run has arrived.")
    _check_day(leaves_on)
    loaded = run.bookings.filter(
        status__in=ShipBooking.WITH_HAULER, accepted_at__isnull=False
    ).aggregate(first=Min("accepted_at"))["first"]
    if loaded and leaves_on > loaded.date() + FURTHEST_LOADED:
        raise ShipsError("Ships on board can wait two weeks at most.")
    if leaves_on != run.leaves_on:
        run.leaves_on = leaves_on
        run.save(update_fields=["leaves_on"])
        messages.tell_run_moved(run, _held(run))
    return run


@transaction.atomic
def set_bookings_open(user, is_open: bool) -> ShipRun:
    rules.locked_settings()
    run = _own_run(user)
    if run.status not in ShipRun.LOADING:
        raise ShipsError("Pilots can't book this run now.")
    if is_open and not rules.can_see_ships(user):
        raise ShipsError("Ships isn't open to you any more.")
    run.status = Run.OPEN if is_open else Run.CLOSED
    run.save(update_fields=["status"])
    return run


@transaction.atomic
def arrive(user) -> ShipRun:
    """The hauler is at the destination: the ships on board go back to
    their pilots. Bookings nobody loaded end once the site has read the
    contracts again (``follow.drop_unsent``): it may not know yet that the
    hauler accepted one."""
    rules.locked_settings()
    run = _own_run(user)
    if run.status == Run.ARRIVED:
        return run
    held = _held(run)
    if not any(b.status in ShipBooking.WITH_HAULER for b in held):
        raise ShipsError(
            "We see no ships on board yet. Contracts take up to 20 minutes."
        )
    run.status = Run.ARRIVED
    run.arrived_at = timezone.now()
    run.save(update_fields=["status", "arrived_at"])
    mark_due(
        [run.character_id],
        [CONTRACTS],
        when=run.arrived_at + timedelta(minutes=6),
    )
    return run


def _cancel(run: ShipRun) -> None:
    held = _held(run)
    for booking in held:
        _finish(booking, Booking.CANCELLED)
    run.status = Run.CANCELLED
    run.finished_at = timezone.now()
    run.save(update_fields=["status", "finished_at"])
    messages.tell_run_cancelled(run, held)


@transaction.atomic
def cancel_run(user) -> ShipRun:
    rules.locked_settings()
    run = _own_run(user)
    if any(b.status in ShipBooking.WITH_HAULER for b in _held(run)):
        raise ShipsError("You have ships on board. Contract them back first.")
    _cancel(run)
    return run


@transaction.atomic
def ask_again(user, booking_id: int) -> ShipBooking:
    """The hauler asks a pilot to replace a contract that isn't right."""
    booking = _booking(booking_id, run__hauler__user=user)
    if booking.status != Booking.SENT or not booking.problem:
        raise ShipsError("This contract is fine to accept.")
    messages.tell_send_again(booking)
    return booking


# Freight managers


def _hauler(user_id: int) -> ShipHauler:
    hauler = (
        ShipHauler.objects.select_related("user")
        .filter(user_id=user_id)
        .first()
    )
    if hauler is None:
        raise ShipsError("This hauler is gone.")
    return hauler


def _decide(hauler: ShipHauler, by, **changes) -> None:
    for field, value in changes.items():
        setattr(hauler, field, value)
    hauler.decided_by = by
    hauler.decided_at = timezone.now()
    hauler.save(update_fields=[*changes, "decided_by", "decided_at"])


@transaction.atomic
def approve_hauler(by, user_id: int, max_value: int) -> ShipHauler:
    settings = rules.locked_settings()
    hauler = _hauler(user_id)
    if hauler.status != Hauler.CHECKING:
        raise ShipsError("This offer is already checked.")
    _decide(
        hauler,
        by,
        status=Hauler.APPROVED,
        max_value=_own_limit(max_value, settings),
    )
    run = live_run(hauler.user)
    if run and run.status == Run.CHECKING:
        if run.leaves_on > rules.today():
            run.status = Run.OPEN
            run.save(update_fields=["status"])
            tell_waiting_route(run)
        else:
            _cancel(run)
            run = None
    messages.tell_checked(
        run,
        hauler.user,
        True,
        f"ship-hauler:{hauler.pk}:{hauler.decided_at.isoformat()}",
    )
    return hauler


def _own_limit(max_value: int, settings: FreightSettings) -> int | None:
    """No limit of their own while it is what new haulers get."""
    return None if max_value == settings.ships_hauler_limit else max_value


@transaction.atomic
def decline_hauler(by, user_id: int) -> ShipHauler:
    rules.locked_settings()
    hauler = _hauler(user_id)
    if hauler.status != Hauler.CHECKING:
        raise ShipsError("This offer is already checked.")
    _decide(hauler, by, status=Hauler.DECLINED)
    run = live_run(hauler.user)
    if run:
        _cancel(run)
    messages.tell_checked(
        None,
        hauler.user,
        False,
        f"ship-hauler:{hauler.pk}:{hauler.decided_at.isoformat()}",
    )
    return hauler


@transaction.atomic
def limit_hauler(by, user_id: int, max_value: int) -> ShipHauler:
    settings = rules.locked_settings()
    hauler = _hauler(user_id)
    if hauler.status != Hauler.APPROVED:
        raise ShipsError("This hauler isn't approved.")
    _decide(hauler, by, max_value=_own_limit(max_value, settings))
    return hauler


@transaction.atomic
def remove_hauler(by, user_id: int) -> ShipHauler:
    """No more runs. Ships already on board are still followed home."""
    rules.locked_settings()
    hauler = _hauler(user_id)
    if hauler.status != Hauler.APPROVED:
        raise ShipsError("This hauler isn't approved.")
    _decide(hauler, by, status=Hauler.REMOVED)
    run = live_run(hauler.user)
    if run is None or run.status == Run.ARRIVED:
        return hauler
    held = _held(run)
    if not any(b.status in ShipBooking.WITH_HAULER for b in held):
        _cancel(run)
        return hauler
    waiting = [b for b in held if b.status not in ShipBooking.WITH_HAULER]
    for booking in waiting:
        _finish(booking, Booking.CANCELLED)
    messages.tell_run_cancelled(run, waiting)
    run.status = Run.CLOSED
    run.save(update_fields=["status"])
    return hauler


@transaction.atomic
def end_booking(booking_id: int) -> ShipBooking:
    """A haul no contract will ever finish: the capital died, or the ships
    went back another way. Frees the room and the hauler."""
    rules.locked_settings()
    booking = _booking(booking_id)
    if booking.status not in ShipBooking.WITH_HAULER:
        raise ShipsError("These ships aren't on board.")
    _finish(booking, Booking.CANCELLED)
    messages.tell_ended(booking)
    return booking
