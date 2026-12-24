"""Every change a buyer or a supplier makes to a ship order."""

from __future__ import annotations

from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from eveonline.character_sync import CONTRACTS, SECTIONS_BY_NAME, has_scopes
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter
from freight.helpers.pricing import contracts_needed
from market.helpers.fitting_buy_check import ensure_jita_check
from market.helpers.fitting_buy_plan import sync_order_items
from market.models import (
    FittingBuyOrder,
    FittingBuyOrderLine,
    FittingBuyOrderStatus,
    ShipOrder,
    ShipOrderLine,
    ShipOrderSettings,
)
from market.ship_orders import messages, pricing

Status = ShipOrder.Status
MAX_SHIPS = 50
MAX_LIVE_ORDERS = 10
# A supplier this late can be left: the buyer may cancel again.
CANCEL_WHEN_LATE = timedelta(days=3)


class ShipOrderError(Exception):
    """Refused, in words for the pilot."""


def can_read_contracts(character: EveCharacter | None) -> bool:
    """The site follows an order by the contracts of its buyer."""
    return character is not None and bool(
        has_scopes(character, SECTIONS_BY_NAME[CONTRACTS])
    )


# Buyers


def place(user, destination_id: int, lines: dict[int, int], price: int):
    """Order ``{fitting_id: quantity}``. ``price`` is what the pilot saw: a
    dearer one is never charged without asking."""
    character = user_primary_character(user)
    if not can_read_contracts(character):
        raise ShipOrderError("Give your main character contract access first.")
    destination = _destination(user, destination_id)
    if not lines or any(quantity < 1 for quantity in lines.values()):
        raise ShipOrderError("Pick at least one ship.")
    if sum(lines.values()) > MAX_SHIPS:
        raise ShipOrderError(f"Order at most {MAX_SHIPS} ships at once.")
    fits = pricing.doctrine_fits(set(lines))
    if any(pk not in fits or fits[pk].parts_isk is None for pk in lines):
        raise ShipOrderError("One of these fits can't be ordered any more.")

    route = destination.route
    settings = ShipOrderSettings.load()
    m3 = sum(fits[pk].m3 * count for pk, count in lines.items())
    parts = sum(fits[pk].parts_isk * count for pk, count in lines.items())
    contracts = contracts_needed(route, m3, parts)
    # The route charges its minimum fee for each contract.
    if m3 < pricing.minimum_m3(route) * contracts:
        raise ShipOrderError(
            "Add more ships: this doesn't cover the smallest freight fee."
        )
    freight = sum(
        pricing.unit_freight(route, fits[pk]) * count
        for pk, count in lines.items()
    )
    unit_prices = {
        pk: pricing.unit_price(route, fits[pk], settings) for pk in lines
    }
    total = sum(unit_prices[pk] * count for pk, count in lines.items())
    if total > price:
        raise ShipOrderError(
            f"The price is now {total:,} ISK. Check it and order again."
        )
    with transaction.atomic():
        # One pilot's orders one at a time, so a double click can't pass the
        # limit.
        type(user).objects.select_for_update().get(pk=user.pk)
        live = ShipOrder.objects.filter(buyer=user, status__in=ShipOrder.LIVE)
        if live.count() >= MAX_LIVE_ORDERS:
            raise ShipOrderError(
                f"You have {MAX_LIVE_ORDERS} orders already. Wait for one."
            )
        order = ShipOrder.objects.create(
            buyer=user,
            character=character,
            destination=destination.location,
            parts_isk=parts,
            freight_isk=freight,
            price=total,
            volume_m3=m3,
            freight_contracts=contracts,
            freight_days=route.days_to_complete,
            ready_on=pricing.ready_on(route.days_to_complete),
        )
        ShipOrderLine.objects.bulk_create(
            ShipOrderLine(
                order=order,
                fitting_id=pk,
                name=fits[pk].name,
                ship_id=fits[pk].ship_id,
                quantity=count,
                unit_parts_isk=fits[pk].parts_isk,
                unit_price=unit_prices[pk],
                parts=fits[pk].parts,
            )
            for pk, count in lines.items()
        )
        messages.queue_suppliers(order)
    return order


def _destination(user, destination_id: int) -> pricing.Destination:
    for destination in pricing.destinations(user):
        if destination.location.location_id == destination_id:
            return destination
    raise ShipOrderError("Ships can't be ordered to this place.")


def supplier_name(order: ShipOrder) -> str:
    character = order.supplier_character
    return character.character_name if character else "Your supplier"


def _locked(**owner) -> ShipOrder:
    order = (
        ShipOrder.objects.select_for_update(of=("self",))
        .select_related(
            "buyer",
            "character",
            "destination",
            "supplier",
            "supplier_character",
        )
        .filter(**owner)
        .first()
    )
    if order is None:
        raise ShipOrderError("This order isn't here any more.")
    return order


def is_late(order: ShipOrder, today: date) -> bool:
    return order.status in ShipOrder.WORKING and order.ready_on < today


def can_cancel(order: ShipOrder, today: date) -> bool:
    """Until a supplier takes it, or when they are days late."""
    return order.status == Status.OPEN or (
        order.status in ShipOrder.WORKING
        and order.ready_on + CANCEL_WHEN_LATE < today
    )


@transaction.atomic
def cancel(user, order_id: int) -> ShipOrder:
    order = _locked(pk=order_id, buyer=user)
    if not can_cancel(order, pricing.today()):
        raise ShipOrderError(
            "A supplier has this order, so it can't stop now."
        )
    close(order, Status.CANCELLED)
    if order.supplier is not None:
        messages.tell_cancelled(order)
    return order


def close(order: ShipOrder, status: str) -> None:
    order.status = status
    order.closed_at = timezone.now()
    order.problem = ShipOrder.Problem.NONE
    order.problem_detail = ""
    order.save()


# Suppliers


def open_orders(user):
    """Orders this pilot can take: not their own, and to places they may see."""
    seen = {row.location.location_id for row in pricing.destinations(user)}
    return ShipOrder.objects.filter(
        status=Status.OPEN, destination_id__in=seen
    ).exclude(buyer=user)


@transaction.atomic
def take(user, order_id: int) -> ShipOrder:
    character = user_primary_character(user)
    if character is None:
        raise ShipOrderError("Pick a main character first.")
    order = _locked(pk=order_id)
    if order.status != Status.OPEN:
        raise ShipOrderError("Another supplier took this order.")
    if not open_orders(user).filter(pk=order.pk).exists():
        raise ShipOrderError("You can't supply this order.")
    order.status = Status.BUYING
    order.supplier = user
    order.supplier_character = character
    order.taken_at = timezone.now()
    order.ready_on = max(
        order.ready_on, pricing.ready_on(order.freight_days, pricing.today())
    )
    _refresh_parts(order)
    order.fitting_order = _shopping_list(order, user)
    order.save()
    transaction.on_commit(
        lambda: ensure_jita_check(order.fitting_order, user, quiet=True)
    )
    messages.tell_taken(order)
    return order


def _refresh_parts(order: ShipOrder) -> None:
    """A fit edited since the order was placed: the supplier buys today's fit,
    so the contract is checked against it too. The price stays."""
    lines = list(order.lines.all())
    fits = pricing.doctrine_fits({line.fitting_id for line in lines})
    for line in lines:
        fit = fits.get(line.fitting_id)
        if fit is not None and fit.ship_id == line.ship_id:
            line.parts = fit.parts
            line.save(update_fields=["parts"])


def _shopping_list(order: ShipOrder, user) -> FittingBuyOrder:
    """A fitting order for the whole ship order, hulls included."""
    shopping = FittingBuyOrder.objects.create(
        owner=user,
        include_hull=True,
        contract_markup_pct=ShipOrderSettings.load().markup_pct,
        notes=f"Ship order for {order.character.character_name}",
    )
    FittingBuyOrderLine.objects.bulk_create(
        FittingBuyOrderLine(
            order=shopping,
            fitting_id=line.fitting_id,
            quantity=line.quantity,
            sort_order=index,
        )
        for index, line in enumerate(order.lines.all())
    )
    sync_order_items(shopping)
    return shopping


# What a supplier marks by hand: the step, and what it must come after.
STEPS = {
    "bought": (Status.BOUGHT, (Status.BUYING,), "bought_at"),
    "sent": (Status.SENT, (Status.BUYING, Status.BOUGHT), "sent_at"),
}


@transaction.atomic
def mark(user, order_id: int, step: str) -> ShipOrder:
    status, after, stamp = STEPS[step]
    order = _locked(pk=order_id, supplier=user)
    if order.status not in after:
        # A second click, or the site found the contract already.
        return order
    order.status = status
    setattr(order, stamp, timezone.now())
    order.save()
    return order


@transaction.atomic
def give_back(user, order_id: int) -> ShipOrder:
    """The order opens again for the others, at the same price."""
    order = _locked(pk=order_id, supplier=user)
    if order.status not in ShipOrder.WORKING:
        raise ShipOrderError("The contract is up already.")
    reopen(order, but=user)
    return order


def reopen(order: ShipOrder, but=None) -> None:
    """``but`` gave it back, so they aren't asked again."""
    name = supplier_name(order)
    if order.fitting_order_id:
        FittingBuyOrder.objects.filter(
            pk=order.fitting_order_id, status=FittingBuyOrderStatus.DRAFT
        ).update(status=FittingBuyOrderStatus.ARCHIVED)
    order.status = Status.OPEN
    order.supplier = order.supplier_character = order.fitting_order = None
    order.taken_at = order.bought_at = order.sent_at = None
    order.problem = order.problem_detail = ""
    # It waits as long as a new order does.
    order.opened_at = timezone.now()
    order.save()
    messages.tell_given_back(order, name)
    messages.queue_suppliers(order, but=but)
