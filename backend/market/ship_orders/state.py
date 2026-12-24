"""What the Ship orders pages read."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta

from pydantic import BaseModel

from eveonline.helpers.characters import user_primary_character
from fittings.models import EveDoctrine
from freight.helpers.pricing import route_max_collateral
from market.models import ShipOrder, ShipOrderSettings
from market.ship_orders import pricing, service
from market.ship_orders.service import can_cancel, is_late, open_orders

Status = ShipOrder.Status


class ShipOrderPlace(BaseModel):
    location_id: int
    name: str


class ShipOrderDoctrine(BaseModel):
    id: int
    name: str


class ShipOrderFit(BaseModel):
    fitting_id: int
    name: str
    ship_id: int
    ship_name: str
    doctrine_ids: list[int]
    # None while a part has no price: it can't be ordered.
    price: int | None
    parts_isk: int | None  # its share of the collateral
    m3: float
    on_contract: int


class ShipOrderCatalog(BaseModel):
    """The Order tab: what can be ordered to one place."""

    can_order: bool  # the main character's contracts can be read
    destinations: list[ShipOrderPlace]
    destination: ShipOrderPlace | None
    doctrines: list[ShipOrderDoctrine]
    fits: list[ShipOrderFit]
    # The smallest order: its volume, and the fee that sets it.
    minimum_m3: int
    minimum_fee: int
    # One freight contract's collateral, when the route has a limit. More
    # takes another contract, with its own minimum fee.
    contract_isk: int | None
    max_ships: int
    ready_on: date | None


class ShipOrderLineOut(BaseModel):
    fitting_id: int
    name: str
    ship_id: int
    quantity: int
    price: int
    parts_isk: int


class ShipOrderPerson(BaseModel):
    character_id: int
    character_name: str


class ShipOrderOut(BaseModel):
    id: int
    status: str
    destination: ShipOrderPlace
    location_name: str
    ships: list[ShipOrderLineOut]
    ship_count: int
    price: int
    buyer: ShipOrderPerson
    supplier: ShipOrderPerson | None
    ordered_on: date
    # The day each step happened, or is expected.
    buying_on: date
    sent_on: date
    ready_on: date
    late: bool
    accept_by: datetime | None
    missing: str


class MyShipOrder(ShipOrderOut):
    can_cancel: bool


class MyShipOrders(BaseModel):
    orders: list[MyShipOrder]


class SupplyOrder(ShipOrderOut):
    """What a supplier sees, before and after taking it."""

    parts_isk: int
    freight_isk: int
    required_isk: int
    you_make: int
    volume_m3: int
    # Each of these courier contracts carries the same share.
    freight_contracts: int
    contract_m3: int
    contract_collateral: int
    contract_reward: int
    fitting_order_id: int | None
    accept_days: int
    problem: str
    problem_detail: str


class ShipOrderSupply(BaseModel):
    supplying: list[SupplyOrder]
    open: list[SupplyOrder]


def catalog(user, destination_id: int | None = None) -> ShipOrderCatalog:
    places = pricing.destinations(user)
    chosen = next(
        (row for row in places if row.location.location_id == destination_id),
        places[0] if places else None,
    )
    fits = pricing.doctrine_fits() if chosen else {}
    stock = pricing.on_contract_there(chosen.location) if chosen else {}
    settings = ShipOrderSettings.load()
    used = {pk for fit in fits.values() for pk in fit.doctrine_ids}
    return ShipOrderCatalog(
        can_order=service.can_read_contracts(user_primary_character(user)),
        destinations=[
            ShipOrderPlace(location_id=row.location.location_id, name=row.name)
            for row in places
        ],
        destination=(
            ShipOrderPlace(
                location_id=chosen.location.location_id, name=chosen.name
            )
            if chosen
            else None
        ),
        doctrines=[
            ShipOrderDoctrine(id=pk, name=name)
            for pk, name in EveDoctrine.objects.filter(pk__in=used)
            .order_by("name")
            .values_list("pk", "name")
        ],
        fits=[
            ShipOrderFit(
                fitting_id=fit.fitting_id,
                name=fit.name,
                ship_id=fit.ship_id,
                ship_name=fit.ship_name,
                doctrine_ids=fit.doctrine_ids,
                price=(
                    None
                    if fit.parts_isk is None
                    else pricing.unit_price(chosen.route, fit, settings)
                ),
                parts_isk=fit.parts_isk,
                m3=fit.m3,
                on_contract=stock.get(fit.fitting_id, 0),
            )
            for fit in fits.values()
        ],
        minimum_m3=pricing.minimum_m3(chosen.route) if chosen else 0,
        minimum_fee=(
            pricing.millions_to_isk(chosen.route.min_fee_millions or 0)
            if chosen
            else 0
        ),
        contract_isk=route_max_collateral(chosen.route) if chosen else None,
        max_ships=service.MAX_SHIPS,
        ready_on=(
            pricing.ready_on(chosen.route.days_to_complete) if chosen else None
        ),
    )


# Orders


def _rows(orders):
    return orders.select_related(
        "character", "supplier_character", "destination"
    ).prefetch_related("lines")


def _person(character) -> ShipOrderPerson | None:
    if character is None:
        return None
    return ShipOrderPerson(
        character_id=character.character_id,
        character_name=character.character_name,
    )


def _order(order: ShipOrder, names: dict[int, str], today: date) -> dict:
    lines = list(order.lines.all())
    ready = order.ready_on
    if order.status == Status.OPEN:
        # Nobody has it yet, so it can't be there before a full round.
        ready = max(ready, pricing.ready_on(order.freight_days, today))
    sent = ready - timedelta(days=order.freight_days)
    buying = sent - timedelta(days=pricing.DAYS_TO_BUY)
    return {
        "id": order.pk,
        "status": order.status,
        "destination": ShipOrderPlace(
            location_id=order.destination_id,
            name=names.get(
                order.destination_id, order.destination.solar_system_name
            ),
        ),
        "location_name": order.destination.location_name,
        "ships": [
            ShipOrderLineOut(
                fitting_id=line.fitting_id,
                name=line.name,
                ship_id=line.ship_id,
                quantity=line.quantity,
                price=line.unit_price * line.quantity,
                parts_isk=line.unit_parts_isk * line.quantity,
            )
            for line in lines
        ],
        "ship_count": sum(line.quantity for line in lines),
        "price": order.price,
        "buyer": _person(order.character),
        "supplier": _person(order.supplier_character),
        "ordered_on": order.created_at.date(),
        "buying_on": order.taken_at.date() if order.taken_at else buying,
        "sent_on": order.sent_at.date() if order.sent_at else sent,
        "ready_on": order.ready_at.date() if order.ready_at else ready,
        "late": is_late(order, today),
        "accept_by": order.accept_by,
        "missing": order.missing,
    }


def my_orders(user) -> MyShipOrders:
    """The pilot's live orders, those with a contract up first."""
    names, today = pricing.freight_places(), pricing.today()
    rows = _rows(
        ShipOrder.objects.filter(buyer=user, status__in=ShipOrder.LIVE)
    ).order_by("-pk")
    return MyShipOrders(
        orders=sorted(
            (
                MyShipOrder(
                    **_order(row, names, today),
                    can_cancel=can_cancel(row, today),
                )
                for row in rows
            ),
            key=lambda order: order.status != Status.READY,
        )
    )


def _supply(order: ShipOrder, names, today, settings) -> SupplyOrder:
    contracts = order.freight_contracts
    return SupplyOrder(
        **_order(order, names, today),
        parts_isk=order.parts_isk,
        freight_isk=order.freight_isk,
        required_isk=order.required_isk,
        you_make=order.supplier_isk,
        volume_m3=math.ceil(order.volume_m3),
        freight_contracts=contracts,
        contract_m3=math.ceil(order.volume_m3 / contracts),
        contract_collateral=math.ceil(order.parts_isk / contracts),
        contract_reward=math.ceil(order.freight_isk / contracts),
        fitting_order_id=order.fitting_order_id,
        accept_days=settings.accept_days,
        problem=order.problem,
        problem_detail=order.problem_detail,
    )


def supply(user) -> ShipOrderSupply:
    names, today = pricing.freight_places(), pricing.today()
    settings = ShipOrderSettings.load()
    mine = ShipOrder.objects.filter(
        supplier=user, status__in=ShipOrder.WITH_SUPPLIER
    )
    return ShipOrderSupply(
        supplying=[
            _supply(row, names, today, settings)
            for row in _rows(mine).order_by("taken_at")
        ],
        open=[
            _supply(row, names, today, settings)
            for row in _rows(open_orders(user)).order_by("ready_on", "pk")
        ],
    )
