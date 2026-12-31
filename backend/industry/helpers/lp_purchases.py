"""Pilots buying LP, or blueprints bought with it, from us.

The buyer sends the ISK first, in a contract, then the LP team sends the LP
or the blueprints. Prices are worked out here from the LP desk settings and
the LP store, never taken from the page. Discord is in lp_purchase_discord.
See docs/industry/lp-sales.md.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from eveuniverse.models import EveIndustryActivityProduct

from discord.models import DiscordUser
from discord.outbox import on_commit_enqueue
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter, EveCorporation
from groups.helpers.feature_access import can_use_feature
from help_tickets.models import HelpRequestCategory
from industry.helpers.corporation_names import eve_corporation_names
from industry.helpers.lp_ledger import (
    LpLedgerError,
    post_ledger_entry,
    resolve_stockpile_for_currency,
)
from industry.helpers.type_breakdown import ACTIVITY_MANUFACTURING
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointPurchase,
    IndustryLoyaltyPointPurchaseItem,
    IndustryLpStoreOffer,
)

logger = logging.getLogger(__name__)

HELP_CATEGORY_CODE = "supply.loyalty-points"
SHIP_CATEGORY_ID = 6
# NPC corporations have no LP wallet a pilot could build from.
NPC_CORPORATION_IDS = range(1_000_000, 2_000_000)
MAX_LP = 1_000_000_000
MAX_SHIPS_PER_TYPE = 1_000

Purchase = IndustryLoyaltyPointPurchase
Status = IndustryLoyaltyPointPurchase.Status
Delivery = IndustryLoyaltyPointPurchase.Delivery

# Action -> (statuses it works from, status it moves the order to).
TEAM_ACTIONS = {
    "take": ((Status.ANSWERING,), Status.AWAITING_ISK),
    "isk_received": ((Status.AWAITING_ISK,), Status.ISK_RECEIVED),
    "sent": ((Status.ISK_RECEIVED,), Status.COMPLETED),
    "cant_fill": (
        (Status.ANSWERING, Status.AWAITING_ISK),
        Status.CANT_FILL,
    ),
    # The way out once we have the ISK.
    "refund": ((Status.ISK_RECEIVED,), Status.REFUNDED),
}
BUYER_ACTIONS = {
    "withdraw": (
        (Status.ANSWERING, Status.AWAITING_ISK),
        Status.WITHDRAWN,
    ),
}


class LpPurchaseError(ValueError):
    """The answer the pilot gets."""


@dataclass(frozen=True)
class ShipOffer:
    """One ship a builder can buy the blueprint of with LP."""

    type_id: int
    name: str
    lp_cost: int
    isk_cost: int


@dataclass(frozen=True)
class Quote:
    quantity: int
    store_isk: int
    fee_percent: int
    total_isk: int


def ship_offers(currency: IndustryLoyaltyPoint) -> list[ShipOffer]:
    """Ships whose blueprint the store sells for LP and ISK alone.

    Offers that also ask for items, and packs of several runs, are left out:
    one blueprint builds one ship. Dearest first.
    """
    offers = list(
        IndustryLpStoreOffer.objects.filter(
            corporation_id=currency.corporation_id,
            quantity=1,
            ak_cost=0,
            lp_cost__gt=0,
        )
        .annotate(asks_for=Count("required_items"))
        .filter(asks_for=0)
        .values_list("type_id", "lp_cost", "isk_cost")
    )
    ships = {
        blueprint_id: (ship_id, name)
        for blueprint_id, ship_id, name in (
            EveIndustryActivityProduct.objects.filter(
                eve_type_id__in={offer[0] for offer in offers},
                activity_id=ACTIVITY_MANUFACTURING,
                product_eve_type__eve_group__eve_category_id=SHIP_CATEGORY_ID,
            ).values_list(
                "eve_type_id", "product_eve_type_id", "product_eve_type__name"
            )
        )
    }
    cheapest: dict[int, ShipOffer] = {}
    for blueprint_id, lp_cost, isk_cost in sorted(
        offers, key=lambda offer: offer[1:]
    ):
        if blueprint_id in ships:
            ship_id, name = ships[blueprint_id]
            cheapest.setdefault(
                ship_id, ShipOffer(ship_id, name, lp_cost, isk_cost)
            )
    return sorted(cheapest.values(), key=lambda s: (-s.lp_cost, s.name))


def quote(
    *,
    isk_per_lp: int,
    fee_percent: int,
    delivery: str,
    quantity: int,
    ships: list[tuple[ShipOffer, int]],
) -> Quote:
    """What an order costs. The fee is on the LP's price, not on the ISK the
    LP store charges, and only when we turn the LP into blueprints."""
    lp_isk = quantity * isk_per_lp
    if delivery == Delivery.LP:
        return Quote(quantity, 0, 0, lp_isk)
    store_isk = sum(ship.isk_cost * count for ship, count in ships)
    fee_isk = (lp_isk * fee_percent + 50) // 100
    return Quote(
        quantity, store_isk, fee_percent, lp_isk + store_isk + fee_isk
    )


def currencies_for_sale():
    """The LP we sell right now: switched on, with a selling price."""
    return IndustryLoyaltyPoint.objects.filter(
        is_active=True, allow_buy=True, sell_isk_per_lp__gt=0
    ).prefetch_related("volume_discounts")


def selling_rate(currency: IndustryLoyaltyPoint, quantity: int) -> int:
    """ISK/LP for an order this big. The best discount it reaches counts for
    every LP in it."""
    return min(
        [
            currency.sell_isk_per_lp,
            *(
                discount.isk_per_lp
                for discount in currency.volume_discounts.all()
                if quantity >= discount.from_lp
            ),
        ]
    )


def help_category() -> HelpRequestCategory | None:
    return HelpRequestCategory.objects.filter(
        code=HELP_CATEGORY_CODE, is_active=True
    ).first()


def needs_ticket(user, currency: IndustryLoyaltyPoint) -> bool:
    """Buyers outside the alliance talk it through in a help ticket first.
    So does everyone while no corporation is set for the ISK contract."""
    return not currency.purchase_contract_to or not can_use_feature(
        user, "industry.loyalty.buy"
    )


def has_discord(user) -> bool:
    return DiscordUser.objects.filter(user=user).exists()


def _characters(user) -> list[EveCharacter]:
    return list(
        EveCharacter.objects.filter(
            owned_by_q(user.id), esi_deleted=False
        ).order_by("character_name")
    )


def _corporation_names(characters) -> dict[int, str]:
    """The player corporations these characters are in. Most alt corporations
    aren't in our own table, so EVE names those (kept for a day)."""
    ids = {
        c.corporation_id
        for c in characters
        if c.corporation_id and c.corporation_id not in NPC_CORPORATION_IDS
    }
    names = dict(
        EveCorporation.objects.filter(corporation_id__in=ids)
        .exclude(name="")
        .values_list("corporation_id", "name")
    )
    names.update(eve_corporation_names(ids - names.keys()))
    return names


def destinations(user) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """(corporations, characters) the user can have LP or blueprints sent to,
    the main character's first."""
    characters = _characters(user)
    primary = user_primary_character(user)
    names = _corporation_names(characters)
    main_corporation = primary.corporation_id if primary else None
    corporations = sorted(
        names.items(), key=lambda row: (row[0] != main_corporation, row[1])
    )
    main_id = primary.character_id if primary else None
    return corporations, sorted(
        ((c.character_id, c.character_name) for c in characters),
        key=lambda row: (row[0] != main_id, row[1]),
    )


def _picked_ships(
    currency: IndustryLoyaltyPoint, items: dict[int, int]
) -> list[tuple[ShipOffer, int]]:
    offers = {ship.type_id: ship for ship in ship_offers(currency)}
    picked = []
    for type_id, count in items.items():
        if type_id not in offers:
            raise LpPurchaseError(
                "One of those ships isn't in the LP store any more."
            )
        if not 1 <= count <= MAX_SHIPS_PER_TYPE:
            raise LpPurchaseError(
                f"Pick 1 to {MAX_SHIPS_PER_TYPE:,} of each ship."
            )
        picked.append((offers[type_id], count))
    return picked


def _check_quantity(
    delivery: str, quantity: int, ships: list[tuple[ShipOffer, int]]
) -> int:
    needed = sum(ship.lp_cost * count for ship, count in ships)
    if delivery == Delivery.BLUEPRINTS:
        if not ships:
            raise LpPurchaseError("Pick the ships you're building.")
        quantity = needed
    if quantity <= 0:
        raise LpPurchaseError("Pick a ship or type an LP amount.")
    if quantity < needed:
        raise LpPurchaseError("That's less LP than those ships need.")
    if quantity > MAX_LP:
        raise LpPurchaseError(f"One order is at most {MAX_LP:,} LP.")
    return quantity


def _send_to(user, delivery: str, send_to_id: int) -> tuple[int, str]:
    corporations, characters = destinations(user)
    allowed = dict(corporations if delivery == Delivery.LP else characters)
    if send_to_id not in allowed:
        raise LpPurchaseError(
            "Pick one of your corporations."
            if delivery == Delivery.LP
            else "Pick one of your characters."
        )
    return send_to_id, allowed[send_to_id]


def _queue_discord(purchase: Purchase, event: str) -> None:
    # pylint: disable=import-outside-toplevel
    from industry.tasks import (
        open_lp_purchase_ticket_task,
        update_lp_purchase_ticket_task,
    )

    if not purchase.uses_ticket:
        # No ticket to say it in: the team hears what the buyer does, and the
        # buyer what the team does.
        if event in ("placed", Status.WITHDRAWN):
            from industry.helpers.lp_purchase_discord import tell_team

            tell_team(purchase, event)
        else:
            from industry.helpers.notifications import emit_lp_purchase

            emit_lp_purchase(purchase)
        return
    if event == "placed":
        on_commit_enqueue(open_lp_purchase_ticket_task, (purchase.pk,), event)
    else:
        on_commit_enqueue(
            update_lp_purchase_ticket_task, (purchase.pk, event), event
        )


@dataclass(frozen=True)
class PricedOrder:
    """An order that could be placed now, at today's price."""

    currency: IndustryLoyaltyPoint
    buyer: EveCharacter
    ships: list[tuple[ShipOffer, int]]
    send_to_name: str
    isk_per_lp: int
    price: Quote
    ticket: bool


def price_order(
    user,
    currency_id: int,
    *,
    delivery: str,
    quantity: int,
    items: dict[int, int],
    send_to_id: int,
) -> PricedOrder:
    """Check an order and price it. LpPurchaseError: it can't be placed."""
    if Purchase.objects.filter(
        buyer=user, status__in=Purchase.OPEN_STATUSES
    ).exists():
        raise LpPurchaseError("You already have an order in progress.")
    currency = currencies_for_sale().filter(pk=currency_id).first()
    if currency is None:
        raise LpPurchaseError("We aren't selling this LP right now.")
    primary = user_primary_character(user)
    if primary is None:
        raise LpPurchaseError("Add a character first.")

    ships = _picked_ships(currency, items)
    quantity = _check_quantity(delivery, quantity, ships)
    _, send_to_name = _send_to(user, delivery, send_to_id)
    rate = selling_rate(currency, quantity)
    price = quote(
        isk_per_lp=rate,
        fee_percent=currency.conversion_fee_percent,
        delivery=delivery,
        quantity=quantity,
        ships=ships,
    )
    ticket = needs_ticket(user, currency)
    if ticket and not has_discord(user):
        raise LpPurchaseError("Connect Discord first.")
    if ticket and help_category() is None:
        raise LpPurchaseError("We can't take orders right now.")
    return PricedOrder(
        currency, primary, ships, send_to_name, rate, price, ticket
    )


@transaction.atomic
def create_purchase(
    user,
    currency_id: int,
    *,
    delivery: str,
    quantity: int,
    items: dict[int, int],
    send_to_id: int,
    expected_total_isk: int,
) -> Purchase:
    """Place an order at today's price.

    ``expected_total_isk`` is what the page showed the buyer: when a price
    changed since, nothing is ordered and they see the new one first.
    """
    # One order at a time: lock the pilot so a double click can't place two.
    get_user_model().objects.select_for_update().get(pk=user.pk)
    order = price_order(
        user,
        currency_id,
        delivery=delivery,
        quantity=quantity,
        items=items,
        send_to_id=send_to_id,
    )
    currency, primary, price = order.currency, order.buyer, order.price
    if price.total_isk != expected_total_isk:
        raise LpPurchaseError("The price changed. Check it and buy again.")

    corporation_names = _corporation_names([primary])
    purchase = Purchase.objects.create(
        loyalty_point=currency,
        buyer=user,
        buyer_character_id=primary.character_id,
        buyer_character_name=primary.character_name,
        buyer_corporation_name=corporation_names.get(
            primary.corporation_id, ""
        ),
        delivery=delivery,
        status=Status.ANSWERING if order.ticket else Status.AWAITING_ISK,
        quantity=price.quantity,
        isk_per_lp=order.isk_per_lp,
        conversion_fee_percent=price.fee_percent,
        store_isk=price.store_isk,
        total_isk=price.total_isk,
        send_to_id=send_to_id,
        send_to_name=order.send_to_name,
        contract_to="" if order.ticket else currency.purchase_contract_to,
        uses_ticket=order.ticket,
    )
    IndustryLoyaltyPointPurchaseItem.objects.bulk_create(
        IndustryLoyaltyPointPurchaseItem(
            purchase=purchase,
            type_id=ship.type_id,
            type_name=ship.name,
            quantity=count,
            lp_cost=ship.lp_cost,
            isk_cost=ship.isk_cost,
        )
        for ship, count in order.ships
    )
    _queue_discord(purchase, "placed")
    return purchase


def _record_lp_sent(purchase: Purchase, user) -> None:
    """Take the LP out of the stockpile's ledger, when it holds that much."""
    stockpile = resolve_stockpile_for_currency(purchase.loyalty_point)
    if stockpile is None:
        return
    try:
        post_ledger_entry(
            stockpile,
            -purchase.quantity,
            purchase.isk_per_lp,
            notes=f"Sold to a buyer, {purchase.reference}",
            user=user,
            counterparty_user=purchase.buyer,
            counterparty_character_name=purchase.send_to_name[:64],
        )
    except LpLedgerError:
        # The LP is sent either way; the ledger only lags behind the game.
        logger.warning(
            "%s is not in the LP ledger", purchase.reference, exc_info=True
        )


@transaction.atomic
def act(purchase_id: int, action: str, user) -> Purchase:
    """Move an order one step. The caller checked who may."""
    purchase = Purchase.objects.select_for_update().get(pk=purchase_id)
    allowed_from, new_status = {**TEAM_ACTIONS, **BUYER_ACTIONS}[action]
    if purchase.status not in allowed_from:
        raise LpPurchaseError(
            f"That order is already: {purchase.get_status_display()}."
        )
    purchase.status = new_status
    purchase.status_changed_at = timezone.now()
    if action in TEAM_ACTIONS:
        purchase.handled_by = user
    if action == "take":
        purchase.contract_to = purchase.loyalty_point.purchase_contract_to
    purchase.save(
        update_fields=[
            "status",
            "status_changed_at",
            "handled_by",
            "contract_to",
        ]
    )
    if new_status == Status.COMPLETED:
        _record_lp_sent(purchase, user)
    _queue_discord(purchase, new_status)
    return purchase
