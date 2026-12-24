"""Ship orders for the e2e site (#3882), called by seed_e2e.

Two priced doctrine fits on the freight route Jita → Amamake, one of the
member's own orders, and one of the fleet commander's to supply. Both were
added to Ship orders as characters.
"""

from decimal import Decimal

from django.contrib.auth.models import User
from esi.models import Scope, Token
from eveuniverse.models import EveCategory, EveGroup, EveType

from eveonline.character_sync import CONTRACTS, SECTIONS_BY_NAME
from eveonline.helpers.characters import user_primary_character
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from groups.helpers.feature_characters import list_character
from market.models import (
    EveMarketItemLocationPrice,
    ShipOrder,
    ShipOrderLine,
)
from market.ship_orders import pricing

MILLION = 1_000_000
FITS = (
    ("Torpedo Typhoon", 644, "Typhoon", 50_000, 230),
    ("10mn Exequror", 634, "Exequror", 10_000, 12),
)


def _fits(baseline) -> None:
    category, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    doctrine = EveDoctrine.objects.create(
        name="Typhoons", type="non_strategic", description="E2E"
    )
    for name, ship_id, ship, packaged, millions in FITS:
        group, _ = EveGroup.objects.get_or_create(
            id=27 if packaged > 10_000 else 26,
            defaults={
                "name": "Battleship" if packaged > 10_000 else "Cruiser",
                "eve_category": category,
                "published": True,
            },
        )
        EveType.objects.update_or_create(
            id=ship_id,
            defaults={
                "name": ship,
                "eve_group": group,
                "volume": packaged * 5,
                "packaged_volume": packaged,
                "published": True,
            },
        )
        EveDoctrineFitting.objects.create(
            doctrine=doctrine,
            fitting=EveFitting.objects.create(
                name=name,
                ship_id=ship_id,
                description="E2E",
                eft_format=f"[{ship}, {name}]\n",
            ),
            role="primary",
        )
        EveMarketItemLocationPrice.objects.update_or_create(
            item_id=ship_id,
            location=baseline,
            defaults={
                "sell_price": Decimal(millions * MILLION),
                "buy_price": Decimal(millions * MILLION),
                "split_price": Decimal(millions * MILLION),
            },
        )


def _order(buyer: User, quantity: int) -> None:
    fit = next(
        fit
        for fit in pricing.doctrine_fits().values()
        if fit.name == FITS[0][0]
    )
    destination = pricing.destinations(buyer)[0]
    freight = pricing.unit_freight(destination.route, fit)
    price = (fit.parts_isk + freight) * 11 // 10
    order = ShipOrder.objects.create(
        buyer=buyer,
        character=user_primary_character(buyer),
        destination=destination.location,
        parts_isk=fit.parts_isk * quantity,
        freight_isk=freight * quantity,
        price=price * quantity,
        volume_m3=fit.m3 * quantity,
        freight_days=3,
        ready_on=pricing.ready_on(3),
    )
    ShipOrderLine.objects.create(
        order=order,
        fitting_id=fit.fitting_id,
        name=fit.name,
        ship_id=fit.ship_id,
        quantity=quantity,
        unit_parts_isk=fit.parts_isk,
        unit_price=price,
        parts=fit.parts,
    )


def let_be_read(user: User, *sections: str) -> None:
    """Give the main character a token with the scopes of these sections."""
    character = user_primary_character(user)
    token, _ = Token.objects.get_or_create(
        user=user,
        character_id=character.character_id,
        character_owner_hash=f"e2e-{character.character_id}",
        defaults={
            "character_name": character.character_name,
            "access_token": "e2e",
            "refresh_token": "e2e",
        },
    )
    for section in sections:
        for scopes in SECTIONS_BY_NAME[section].scopes:
            for name in scopes:
                token.scopes.add(
                    Scope.objects.get_or_create(
                        name=name, defaults={"help_text": name}
                    )[0]
                )


def seed_ship_orders(member: User, buyer: User) -> None:
    for user in (member, buyer):
        list_character("market.ship_orders", user_primary_character(user))
    let_be_read(member, CONTRACTS)
    _fits(pricing.baseline_location())
    _order(member, 2)
    _order(buyer, 3)
