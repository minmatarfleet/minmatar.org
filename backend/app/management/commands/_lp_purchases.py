"""Selling LP to us and buying it from us, for their specs (#3790).

Tribal Liberation Force has 2.4M LP for sale and a corporation to send the
ISK contract to, so an alliance pilot orders without a ticket. The FC has a
buyer for their LP; the member sold some before. Everything here is invented.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveIndustryActivityProduct, EveType

from eveonline.helpers.characters import user_primary_character
from help_tickets.models import HelpRequestCategory
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointMarketOrderClaim,
    IndustryLoyaltyPointPurchase,
    IndustryLoyaltyPointPurchaseItem,
    IndustryLpStoreOffer,
)

TLF = 1000182
MANUFACTURING = 1
SHIP_CATEGORY = 6
BUYER = "Boreal Foundry"  # a corporation from _associates.py
# Ship type, name, LP, ISK.
SHIPS = (
    (17732, "Tempest Fleet Issue", 100_000, 20_000_000),
    (33157, "Hurricane Fleet Issue", 40_000, 10_000_000),
    (17713, "Stabber Fleet Issue", 18_000, 5_000_000),
    (17812, "Republic Fleet Firetail", 4_000, 2_000_000),
)


def _seed_ships() -> None:
    for number, (ship_id, name, lp_cost, isk_cost) in enumerate(SHIPS, 1):
        # The category, group and type rows the offer query joins.
        ship, _ = EveType.objects.get_or_create(
            id=ship_id,
            defaults={
                "name": name,
                "published": True,
                "eve_group": _ship_group(),
            },
        )
        blueprint, _ = EveType.objects.get_or_create(
            id=ship_id + 1_000_000,
            defaults={
                "name": f"{name} Blueprint",
                "published": True,
                "eve_group": ship.eve_group,
            },
        )
        EveIndustryActivityProduct.objects.get_or_create(
            eve_type=blueprint,
            activity_id=MANUFACTURING,
            product_eve_type=ship,
            defaults={"quantity": 1},
        )
        IndustryLpStoreOffer.objects.create(
            offer_id=100 + number,
            corporation_id=TLF,
            type_id=blueprint.id,
            lp_cost=lp_cost,
            isk_cost=isk_cost,
            quantity=1,
        )


def _ship_group():
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveCategory, EveGroup

    category, _ = EveCategory.objects.get_or_create(
        id=SHIP_CATEGORY, defaults={"name": "Ship", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=990_006,
        defaults={
            "name": "Fleet ships",
            "published": True,
            "eve_category": category,
        },
    )
    return group


def _seed_sale(currency, seller: User, claimer: User, quantity, status, days):
    character = user_primary_character(seller)
    order = IndustryLoyaltyPointMarketOrder.objects.create(
        loyalty_point=currency,
        side="sell",
        quantity=quantity,
        isk_per_lp=700,
        status=status,
        created_by=seller,
        claimed_by=claimer,
        seller_character_id=character.character_id,
        seller_character_name=character.character_name,
        completed_at=(
            timezone.now() - timedelta(days=days)
            if status == "completed"
            else None
        ),
    )
    IndustryLoyaltyPointMarketOrderClaim.objects.create(
        order=order,
        amount=quantity,
        destination_character_name=BUYER,
        destination_corporation_name=BUYER,
        claimed_by=claimer,
    )
    IndustryLoyaltyPointMarketOrder.objects.filter(pk=order.pk).update(
        created_at=timezone.now() - timedelta(days=days, hours=28)
    )


def seed_lp_purchases(admin: User, member: User, fc: User) -> None:
    IndustryLoyaltyPoint.objects.filter(corporation_id=TLF).update(
        allow_buy=True,
        lp_for_sale=2_400_000,
        purchase_contract_to="Harbour Conversion Desk",
    )
    currency = IndustryLoyaltyPoint.objects.get(corporation_id=TLF)
    HelpRequestCategory.objects.get_or_create(
        code="supply.loyalty-points", defaults={"title": "Loyalty points"}
    )
    _seed_ships()
    _seed_sale(currency, member, admin, 2_000_000, "completed", 20)
    _seed_sale(currency, fc, admin, 1_800_000, "awaiting_lp", 0)

    # On the LP desk: an order whose ISK contract has arrived.
    character = user_primary_character(fc)
    purchase = IndustryLoyaltyPointPurchase.objects.create(
        loyalty_point=currency,
        buyer=fc,
        buyer_character_id=character.character_id,
        buyer_character_name=character.character_name,
        delivery="blueprints",
        quantity=236_000,
        isk_per_lp=700,
        conversion_fee_percent=10,
        store_isk=50_000_000,
        total_isk=231_720_000,
        send_to_id=character.character_id,
        send_to_name=character.character_name,
        contract_to=currency.purchase_contract_to,
        status="isk_received",
    )
    for (type_id, name, lp_cost, isk_cost), quantity in zip(SHIPS, (2, 0, 2)):
        if quantity:
            IndustryLoyaltyPointPurchaseItem.objects.create(
                purchase=purchase,
                type_id=type_id,
                type_name=name,
                quantity=quantity,
                lp_cost=lp_cost,
                isk_cost=isk_cost,
            )
