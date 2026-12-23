"""What the Ships tab shows: the pilot's own view, the hauler's run and the
managers' overview."""

from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel

from freight.models import (
    FreightSettings,
    ShipBooking,
    ShipHauler,
    ShipHaulWait,
)
from freight.ships import rules, service
from freight.ships.tickets import ticket_url

Booking = ShipBooking.Status


class ShipPlace(BaseModel):
    location_id: int
    name: str


class ShipRoute(BaseModel):
    origin: ShipPlace
    destination: ShipPlace


class OwnShip(BaseModel):
    item_id: int
    type_id: int
    name: str
    character_name: str
    location_id: int
    value: int
    m3: int
    fee: int


class HaulerRun(BaseModel):
    """A run a pilot can book. Never more than the day it leaves."""

    run_id: int
    character_id: int
    character_name: str
    ship_type_id: int
    ship_name: str
    origin_id: int
    destination_id: int
    leaves_on: date
    delivered: int
    room_value: int
    room_m3: int


class BookedShip(BaseModel):
    type_id: int
    name: str
    fee: int


class ShipBookingOut(BaseModel):
    booking_id: int
    status: str
    character_id: int
    character_name: str
    ships: list[BookedShip]
    value: int
    fee: int
    # The ships' new name and the contract's description.
    title: str
    # Why the hauler shouldn't accept the contract: "ships", "price",
    # "cargo" or "value", with what it holds. Empty when it is fine.
    problem: str = ""
    problem_detail: str = ""
    contract_checked: bool = False


class MyBooking(ShipBookingOut):
    origin: ShipPlace
    destination: ShipPlace
    hauler_id: int
    hauler_name: str
    leaves_on: date
    send_by: date
    due_on: date
    days_late: int = 0
    # Open while a ticket is on its way; the link once it is there.
    help_asked: bool = False
    ticket_url: str = ""


class RunOut(BaseModel):
    run_id: int
    status: str
    character_id: int
    character_name: str
    ship_type_id: int
    ship_name: str
    origin: ShipPlace
    destination: ShipPlace
    leaves_on: date
    due_on: date
    limit: int
    value: int
    bay_m3: int
    m3: int
    earns: int
    bookings: list[ShipBookingOut]


class ShipsState(BaseModel):
    """The Ships tab for one pilot. Off the list, only what they already
    booked or haul is filled in."""

    can_book: bool
    assets_seen: bool = False
    routes: list[ShipRoute] = []
    ships: list[OwnShip] = []
    runs: list[HaulerRun] = []
    program_limit: int = 0
    program_room: int = 0
    deliver_days: int = 0
    has_capital: bool = False
    waiting_for_room: bool = False
    waiting_routes: list[ShipRoute] = []
    bookings: list[MyBooking] = []
    run: Optional[RunOut] = None


class OfferCapital(BaseModel):
    character_id: int
    character_name: str
    type_id: int
    name: str
    bay_m3: int
    # The site can't read this character's contracts yet.
    needs_access: bool


class OfferOptions(BaseModel):
    capitals: list[OfferCapital]
    routes: list[ShipRoute]
    limit: int
    # A freight manager checks this pilot's offer first.
    needs_check: bool


def _place(location, names) -> ShipPlace:
    found = names.get(location.location_id)
    return ShipPlace(
        location_id=location.location_id,
        name=found.name if found else location.solar_system_name,
    )


def _route(pair) -> ShipRoute:
    return ShipRoute(
        origin=ShipPlace(location_id=pair[0].location_id, name=pair[0].name),
        destination=ShipPlace(
            location_id=pair[1].location_id, name=pair[1].name
        ),
    )


def _booking(booking: ShipBooking, destination: ShipPlace) -> dict:
    return {
        "booking_id": booking.pk,
        "status": booking.status,
        "character_id": booking.character.character_id,
        "character_name": booking.character.character_name,
        "ships": [
            BookedShip(type_id=item.type_id, name=item.name, fee=item.fee)
            for item in booking.items.all()
        ],
        "value": booking.value,
        "fee": booking.fee,
        "title": rules.contract_title(
            booking.character.character_name, destination.name
        ),
        "problem": booking.problem,
        "problem_detail": booking.problem_detail,
        "contract_checked": booking.contract_checked,
    }


def _my_bookings(user, names, settings) -> list[MyBooking]:
    out = []
    rows = (
        ShipBooking.objects.filter(pilot=user, status__in=ShipBooking.HOLDING)
        .select_related(
            "character",
            "ticket",
            "run__character",
            "run__origin",
            "run__destination",
        )
        .prefetch_related("items")
        .order_by("run__leaves_on", "pk")
    )
    for booking in rows:
        run = booking.run
        destination = _place(run.destination, names)
        due = rules.due_on(run, settings)
        out.append(
            MyBooking(
                **_booking(booking, destination),
                origin=_place(run.origin, names),
                destination=destination,
                hauler_id=run.character.character_id,
                hauler_name=run.character.character_name,
                leaves_on=run.leaves_on,
                send_by=rules.send_by(run),
                due_on=due,
                # The clock stops when the contract back is there.
                days_late=(
                    max((rules.today() - due).days, 0)
                    if booking.status == Booking.ON_BOARD
                    else 0
                ),
                help_asked=booking.help_asked_at is not None,
                ticket_url=ticket_url(booking),
            )
        )
    return out


def run_out(user, names, settings) -> RunOut | None:
    run = service.live_run(user)
    if run is None:
        return None
    destination = _place(run.destination, names)
    load = rules.loads([run.pk]).get(run.pk, rules.Load())
    bookings = (
        run.bookings.filter(
            status__in=(*ShipBooking.HOLDING, Booking.DELIVERED)
        )
        .select_related("character")
        .prefetch_related("items")
        .order_by("created_at", "pk")
    )
    return RunOut(
        run_id=run.pk,
        status=run.status,
        character_id=run.character.character_id,
        character_name=run.character.character_name,
        ship_type_id=run.ship_type_id,
        ship_name=run.ship_name,
        origin=_place(run.origin, names),
        destination=destination,
        leaves_on=run.leaves_on,
        due_on=rules.due_on(run, settings),
        limit=rules.hauler_limit(run.hauler, settings),
        value=load.value,
        bay_m3=run.bay_m3,
        m3=load.m3,
        earns=load.fee,
        bookings=[
            ShipBookingOut(**_booking(booking, destination))
            for booking in bookings
        ],
    )


def _runs(user, room: int, settings) -> list[HaulerRun]:
    runs = [r for r in rules.open_runs() if r.hauler.user_id != user.pk]
    loads = rules.loads([run.pk for run in runs])
    delivered = rules.delivered_counts({run.hauler_id for run in runs})
    out = []
    for run in runs:
        load = loads.get(run.pk, rules.Load())
        left = rules.hauler_limit(run.hauler, settings) - load.value
        out.append(
            HaulerRun(
                run_id=run.pk,
                character_id=run.character.character_id,
                character_name=run.character.character_name,
                ship_type_id=run.ship_type_id,
                ship_name=run.ship_name,
                origin_id=run.origin_id,
                destination_id=run.destination_id,
                leaves_on=run.leaves_on,
                delivered=delivered.get(run.hauler_id, 0),
                room_value=max(min(left, room), 0),
                room_m3=max(run.bay_m3 - load.m3, 0),
            )
        )
    return out


def ships_state(user) -> ShipsState:
    settings = FreightSettings.load()
    names = rules.places()
    state = ShipsState(
        can_book=rules.can_see_ships(user),
        deliver_days=settings.ships_deliver_days,
        bookings=_my_bookings(user, names, settings),
        run=run_out(user, names, settings),
    )
    if not state.can_book:
        return state
    room = rules.program_room(settings)
    ships = rules.pilot_ships(user, settings)
    runs = _runs(user, room, settings)
    all_routes = rules.routes(names)
    # Where the pilot has ships to move, and staging always.
    origins = {ship.location_id for ship in ships}
    offered = [
        pair
        for pair in all_routes
        if pair[0].is_staging or pair[0].location_id in origins
    ]
    waits = list(ShipHaulWait.objects.filter(user=user))
    waiting = {(wait.origin_id, wait.destination_id) for wait in waits}
    state.assets_seen = rules.assets_seen(user)
    state.routes = [_route(pair) for pair in offered]
    state.ships = [
        OwnShip(
            item_id=ship.item_id,
            type_id=ship.type_id,
            name=ship.name,
            character_name=ship.character_name,
            location_id=ship.location_id,
            value=ship.value,
            m3=ship.m3,
            fee=ship.fee,
        )
        for ship in ships
    ]
    state.runs = runs
    state.program_limit = settings.ships_program_limit
    state.program_room = room
    state.has_capital = bool(rules.capital_owner_ids([user.pk]))
    state.waiting_for_room = (None, None) in waiting
    state.waiting_routes = [
        _route(pair)
        for pair in all_routes
        if (pair[0].location_id, pair[1].location_id) in waiting
    ]
    return state


def offer_options(user) -> OfferOptions:
    settings = FreightSettings.load()
    hauler = ShipHauler.objects.filter(user=user).first()
    approved = (
        hauler is not None and hauler.status == ShipHauler.Status.APPROVED
    )
    capitals = rules.pilot_capitals(user)
    access = {
        character.pk: service.can_read_contracts(character)
        for character in user.evecharacter_set.filter(
            pk__in={capital.character_pk for capital in capitals}
        )
    }
    return OfferOptions(
        capitals=[
            OfferCapital(
                character_id=capital.character_id,
                character_name=capital.character_name,
                type_id=capital.type_id,
                name=capital.name,
                bay_m3=capital.bay_m3,
                needs_access=not access.get(capital.character_pk, False),
            )
            for capital in capitals
        ],
        routes=[_route(pair) for pair in rules.routes()],
        limit=(
            rules.hauler_limit(hauler, settings)
            if approved
            else settings.ships_hauler_limit
        ),
        needs_check=not approved,
    )
