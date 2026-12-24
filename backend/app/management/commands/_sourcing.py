"""Sourcing for the e2e site (#3889), called by seed_e2e.

Two past fitting orders of the admin's that paid far too much for two parts, so
the site recommends them, and two parts the fleet commander posted for pilots.
The admin can post, and the member gave market access.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from eveonline.character_sync import CONTRACTS, ORDERS, WALLET
from eveonline.helpers.characters import user_primary_character
from market.helpers.pricing import baseline_location, baseline_region_id
from market.models import (
    EveMarketItemHistory,
    EveMarketItemLocationPrice,
    FittingBuyOrder,
    FittingBuyOrderItem,
    SourcingItem,
    SourcingPosting,
)

from ._ship_orders import let_be_read

MILLION = 1_000_000
# Type id, name, Jita buy and sell in millions.
RECOMMENDED = (
    (18819, "Centum A-Type Kinetic Energized Membrane", 36, 41),
    (15705, "Republic Fleet EM Armor Hardener", 18, 21),
)
POSTED = (
    (18883, "Corelum C-Type Thermal Energized Membrane", 4, 6, 60),
    (31021, "Large Thermal Armor Reinforcer I", 6, 7, 120),
)


def _part(type_id: int, name: str, buy: int, sell: int) -> None:
    category, _ = EveCategory.objects.get_or_create(
        id=7, defaults={"name": "Module", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=326,
        defaults={
            "name": "Energized Armor Membrane",
            "eve_category": category,
            "published": True,
        },
    )
    EveType.objects.get_or_create(
        id=type_id,
        defaults={"name": name, "eve_group": group, "published": True},
    )
    EveMarketItemLocationPrice.objects.update_or_create(
        item_id=type_id,
        location=baseline_location(),
        defaults={
            "buy_price": Decimal(buy * MILLION),
            "sell_price": Decimal(sell * MILLION),
            "split_price": Decimal((buy + sell) * MILLION) / 2,
        },
    )
    today = timezone.now().date()
    EveMarketItemHistory.objects.bulk_create(
        EveMarketItemHistory(
            region_id=baseline_region_id(),
            item_id=type_id,
            date=today - timedelta(days=ago),
            average=sell * MILLION,
            highest=sell * MILLION,
            lowest=buy * MILLION,
            order_count=5,
            volume=20,
        )
        for ago in range(60)
    )


def seed_sourcing(admin: User, member: User, poster: User) -> None:
    let_be_read(admin, CONTRACTS)
    let_be_read(member, ORDERS, WALLET, CONTRACTS)
    now = timezone.now()
    for type_id, name, buy, sell in RECOMMENDED:
        _part(type_id, name, buy, sell)
    for days_ago in (6, 20):
        order = FittingBuyOrder.objects.create(
            owner=admin,
            status="completed",
            created_at=now - timedelta(days=days_ago),
        )
        for type_id, _, _, sell in RECOMMENDED:
            FittingBuyOrderItem.objects.create(
                order=order,
                eve_type_id=type_id,
                buy_qty=10,
                unit_price=sell * 2 * MILLION,
            )
    posting = SourcingPosting.objects.create(
        poster=poster,
        character=user_primary_character(poster),
        created_at=now,
        due_at=now + timedelta(days=14),
    )
    for type_id, name, buy, sell, quantity in POSTED:
        _part(type_id, name, buy, sell)
        SourcingItem.objects.create(
            posting=posting,
            eve_type_id=type_id,
            quantity=quantity,
            max_price=(buy + sell) * MILLION // 2,
        )
