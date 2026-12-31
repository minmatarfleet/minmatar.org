"""Seeding orders: one on the way per pilot and market, for 3 days."""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from ninja.errors import HttpError

from eveonline.helpers.characters.identity import primary_refs_for_users
from eveonline.models import EveLocation
from market.helpers.contract_access import can_see_contracts
from market.helpers.seeding.quote import seeding_quote
from market.models import (
    MarketSeedingOrder,
    MarketSeedingOrderLine,
    SeedingHaul,
)
from market.models.seeding_order import SEEDING_ORDER_LIFETIME


def _line_key(line: MarketSeedingOrderLine) -> dict:
    return {
        "type_id": line.item_id,
        "fitting_id": line.fitting_id,
        "quantity": line.quantity,
    }


def _public_line(line: MarketSeedingOrderLine) -> dict:
    is_item = line.item_id is not None
    return {
        **_line_key(line),
        "name": line.item.name if is_item else line.fitting.name,
        "icon_type_id": line.item_id if is_item else line.fitting.ship_id,
    }


def seeding_orders(location: EveLocation, user) -> list[dict]:
    """Every order on its way, the viewer's own first, then the freshest.
    Only the owner gets the ISK. Other pilots' fits are for those who see
    contracts."""
    sees_fits = can_see_contracts(user)
    orders = list(
        MarketSeedingOrder.objects.on_the_way()
        .filter(location=location, owner__is_active=True)
        .select_related("owner")
        .prefetch_related("lines__item", "lines__fitting")
    )
    mains = primary_refs_for_users(order.owner_id for order in orders)
    orders.sort(key=lambda order: (order.owner_id != user.id, -order.id))
    serialized = []
    for order in orders:
        character_id, name = mains.get(
            order.owner_id, (0, order.owner.username)
        )
        is_mine = order.owner_id == user.id
        lines = [
            line
            for line in order.lines.all()
            if is_mine or sees_fits or not line.fitting_id
        ]
        # Its items are gone from the site, or it only has hidden fits.
        if not lines:
            continue
        serialized.append(
            {
                "id": order.id,
                "is_mine": is_mine,
                "character_id": character_id,
                "character_name": name,
                "expires_at": order.expires_at.isoformat(),
                "lines": [_public_line(line) for line in lines],
                "haul": order.haul if is_mine else None,
                "quote": (
                    seeding_quote(
                        location,
                        [_line_key(line) for line in lines],
                        drop_unknown=True,
                    )
                    if is_mine
                    else None
                ),
            }
        )
    return serialized


def save_seeding_order(
    location: EveLocation, user, lines: list[dict], haul: str
) -> int:
    """Create the pilot's order here, or replace what is on it."""
    quote = seeding_quote(location, lines)
    if quote["freight"] is None:
        haul = SeedingHaul.SELF
    now = timezone.now()
    with transaction.atomic():
        # Two clicks at once must not make two orders.
        User.objects.select_for_update().get(pk=user.pk)
        order = (
            MarketSeedingOrder.objects.on_the_way()
            .filter(owner=user, location=location)
            .first()
        ) or MarketSeedingOrder(owner=user, location=location)
        order.haul = haul
        order.expires_at = now + SEEDING_ORDER_LIFETIME
        order.save()
        order.lines.all().delete()
        MarketSeedingOrderLine.objects.bulk_create(
            MarketSeedingOrderLine(
                order=order,
                item_id=line["type_id"],
                fitting_id=line["fitting_id"],
                quantity=line["quantity"],
            )
            for line in quote["lines"]
        )
    return order.id


def _own_open_orders(order_id: int, user):
    orders = MarketSeedingOrder.objects.on_the_way().filter(
        pk=order_id, owner=user
    )
    if not orders.exists():
        raise HttpError(404, "This order isn't on its way any more.")
    return orders


def set_seeding_haul(order_id: int, user, haul: str) -> None:
    _own_open_orders(order_id, user).update(haul=haul)


def close_seeding_order(order_id: int, user, status: str) -> None:
    """Mark the pilot's own order as listed or cancelled."""
    _own_open_orders(order_id, user).update(
        status=status, closed_at=timezone.now()
    )
