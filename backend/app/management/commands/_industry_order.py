"""Industry orders: one with a navy ship, for who helps with it and the LP it
needs (#3817), and one with ships to fit (#3891).

Pilots and amounts are invented; the types are as in the SDE.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveMarketPrice

from eveonline.models import EveCharacter
from fittings.models import EveFitting
from industry.models import (
    IndustryLpStoreOffer,
    IndustryOrder,
    IndustryOrderBlueprintCoordinator,
    IndustryOrderItem,
    IndustryOrderItemAssignment,
    IndustryOrderLpOffer,
    IndustryOrderMineralCoordinator,
)
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)

from ._build_planner import PYERITE, TRITANIUM, seed_recipe, seed_type

ORDER_WITH_NAVY_SHIP = 3817
ORDER_WITH_FITTINGS = 3891
IMPERIAL_CRUSADE = 1000179
APOCALYPSE_NAVY = 17726
TYPHOON = 644
NANITES, PLASTICS = 2463, 2312
PILOTS = {
    99381711: "Rurik Valtane",
    99381712: "Vessa Korder",
}


def seed_order_with_navy_ship(contractor: EveCharacter, readers: list[User]):
    """After seed_build_planner (the Typhoon) and seed_buyback (the stock)."""
    program, _ = OnboardingProgram.objects.get_or_create(
        program_type=OnboardingProgramType.ORDERS
    )
    for user in readers:
        UserOnboardingAcknowledgment.objects.create(
            user=user, program=program, acknowledged_version=program.version
        )

    navy = seed_type(APOCALYPSE_NAVY, "Apocalypse Navy Issue", 6, 27, 50_000)
    seed_recipe(
        navy,
        {TRITANIUM: 200_000, PYERITE: 50_000, NANITES: 3_000, PLASTICS: 4_000},
    )
    IndustryLpStoreOffer.objects.create(
        offer_id=3817,
        corporation_id=IMPERIAL_CRUSADE,
        type_id=APOCALYPSE_NAVY + 2_000_000,
        lp_cost=100_000,
        isk_cost=30_000_000,
        quantity=1,
    )

    rurik, vessa = (
        EveCharacter.objects.create(character_id=pk, character_name=name)
        for pk, name in PILOTS.items()
    )
    order = IndustryOrder.objects.create(
        id=ORDER_WITH_NAVY_SHIP,
        character=contractor,
        needed_by=timezone.now().date() + timedelta(days=28),
        contract_to="Minmatar Fleet Holdings",
    )
    typhoons = IndustryOrderItem.objects.create(
        order=order, eve_type_id=TYPHOON, quantity=80
    )
    IndustryOrderItem.objects.create(order=order, eve_type=navy, quantity=40)
    IndustryOrderItemAssignment.objects.create(
        order_item=typhoons, character=vessa, quantity=30
    )
    blueprints = IndustryOrderBlueprintCoordinator.objects.create(
        order=order, character=vessa
    )
    blueprints.eve_types.set([TYPHOON])
    minerals = IndustryOrderMineralCoordinator.objects.create(
        order=order, character=rurik
    )
    minerals.eve_types.set([TRITANIUM])
    IndustryOrderLpOffer.objects.create(
        order=order,
        character=rurik,
        corporation_id=IMPERIAL_CRUSADE,
        quantity=1_500_000,
    )


def seed_order_with_fittings(contractor: EveCharacter, builder: EveCharacter):
    """After seed_order_with_navy_ship. The builder claimed 10 of the 20
    Typhoons, whose fitting is included; the contractor fits the 12 navy
    Apocalypses, and the site has two fits for them."""
    for type_id, name, price in (
        (22291, "Ballistic Control System II", 500_000),
        (3841, "Large Shield Extender II", 2_000_000),
    ):
        eve_type = seed_type(type_id, name, 7, 60, 5)
        EveMarketPrice.objects.update_or_create(
            eve_type=eve_type, defaults={"average_price": price}
        )
    for name, extenders in (("Beam Apocalypse", 1), ("Pulse Apocalypse", 3)):
        EveFitting.objects.create(
            name=name,
            ship_id=APOCALYPSE_NAVY,
            description="",
            eft_format="\n".join(
                [
                    f"[Apocalypse Navy Issue, {name}]",
                    "Ballistic Control System II",
                    *["Large Shield Extender II"] * extenders,
                ]
            ),
        )
    order = IndustryOrder.objects.create(
        id=ORDER_WITH_FITTINGS,
        character=contractor,
        needed_by=timezone.now().date() + timedelta(days=28),
        contract_to="Minmatar Fleet Holdings",
    )
    typhoons = IndustryOrderItem.objects.create(
        order=order,
        eve_type_id=TYPHOON,
        quantity=20,
        fit_eft=(
            "[Typhoon, Torpedo Typhoon]\n"
            "Ballistic Control System II\n"
            "Large Shield Extender II\n"
            "Large Shield Extender II"
        ),
    )
    IndustryOrderItem.objects.create(
        order=order, eve_type_id=APOCALYPSE_NAVY, quantity=12
    )
    IndustryOrderItemAssignment.objects.create(
        order_item=typhoons, character=builder, quantity=10
    )
