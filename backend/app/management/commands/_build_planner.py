"""Ships worth building, for the build planner's spec (#3783).

A Hurricane, a Typhoon and a Stabber sell in Amamake. Amamake and Huola can
build them: Huola's jobs are cheaper, but nothing is delivered there on a
route, so it pays for a whole trip. A Sabre has to be invented and sells in
Jita. Tritanium comes as ore: the member refines badly, the fleet commander
well and for others. Twelve Stabbers waste less than ten. The fleet commander
also has Sabre copies and Tritanium in Amamake. Recipes and prices are
invented.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivity,
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveType,
)

from eveonline.helpers.characters import user_primary_character
from eveonline.models import (
    EveCharacterBlueprint,
    EveCharacterSkill,
    EveLocation,
)
from industry.helpers.refiners import SKILL_IDS
from industry.models import (
    CharacterStock,
    IndustrySystemCostIndex,
    InventionDecryptor,
    InventionOutcome,
    RefiningHelper,
)
from market.models import (
    EveMarketInferredSale,
    EveMarketItemHistory,
    EveMarketItemLocationPrice,
    EveMarketItemOrder,
)

MANUFACTURING = 1
THE_FORGE = 10000002
SOTIYO = 35827
TRITANIUM = 34
PYERITE = 35
REGULATOR = 57478
DATACORE = 20418
VELDSPAR = 62516
TOOL = 11478
DECRYPTOR = 34201
SABRE = 22456
# Material or part: name, category, group, Jita price, volume.
PARTS = {
    TRITANIUM: ("Tritanium", 4, 18, 4, 0.01),
    PYERITE: ("Pyerite", 4, 18, 17, 0.01),
    REGULATOR: ("Core Temperature Regulator", 17, 334, 1_400_000, 1),
    DATACORE: ("Datacore - Electronic Engineering", 17, 333, 100_000, 0.1),
    DECRYPTOR: ("Accelerant Decryptor", 35, 1304, 500_000, 0.1),
    VELDSPAR: ("Compressed Veldspar", 25, 462, 12, 0.001),
    TOOL: ("R.A.M.- Starship Tech", 17, 332, 200_000, 0.04),
    SABRE: ("Sabre", 6, 541, 60_000_000, 5_000),
}
# Ship: name, cheapest listing, sold in 4 weeks, Tritanium, Pyerite, regulators.
SHIPS = {
    24702: ("Hurricane", 62_000_000, 39, 1_000_000, 200_000, 25),
    644: ("Typhoon", 185_000_000, 32, 2_000_000, 500_000, 110),
    622: ("Stabber", 14_000_000, 12, 300_000, 100_000, 6),
}


def seed_type(type_id, name, category_id, group_id, volume) -> EveType:
    category, _ = EveCategory.objects.get_or_create(
        id=category_id,
        defaults={"name": f"Category {category_id}", "published": True},
    )
    group, _ = EveGroup.objects.get_or_create(
        id=group_id,
        defaults={
            "name": f"Group {group_id}",
            "published": True,
            "eve_category": category,
        },
    )
    eve_type, _ = EveType.objects.update_or_create(
        id=type_id,
        defaults={
            "name": name,
            "published": True,
            "eve_group": group,
            "volume": volume,
            "packaged_volume": volume,
        },
    )
    return eve_type


def seed_recipe(product: EveType, materials: dict, quantity: int = 1) -> None:
    blueprint = seed_type(
        product.id + 2_000_000, f"{product.name} Blueprint", 9, 105, 0.01
    )
    EveIndustryActivityProduct.objects.create(
        eve_type=blueprint,
        activity_id=MANUFACTURING,
        product_eve_type=product,
        quantity=quantity,
    )
    EveIndustryActivityDuration.objects.create(
        eve_type=blueprint, activity_id=MANUFACTURING, time=3600
    )
    EveIndustryActivityMaterial.objects.bulk_create(
        EveIndustryActivityMaterial(
            eve_type=blueprint,
            activity_id=MANUFACTURING,
            material_eve_type_id=type_id,
            quantity=needed,
        )
        for type_id, needed in materials.items()
    )


def seed_build_planner() -> None:
    now = timezone.now()
    jita = EveLocation.objects.get(location_id=1035000000001)
    jita.price_baseline = True
    jita.save(update_fields=["price_baseline"])
    market = EveLocation.objects.get(location_id=1035000000002)
    for location_id, system_id, system_name, index in (
        (1035000000004, market.solar_system_id, "Amamake", 0.05),
        (1035000000005, 30003067, "Huola", 0.02),
    ):
        EveLocation.objects.create(
            location_id=location_id,
            location_name=f"{system_name} - E2E Shipyard",
            short_name="E2E Shipyard",
            solar_system_id=system_id,
            solar_system_name=system_name,
            is_structure=True,
            type_id=SOTIYO,
            industry_facility_tax=0.01,
        )
        IndustrySystemCostIndex.objects.create(
            solar_system_id=system_id,
            manufacturing=index,
            invention=index,
            copying=index,
        )

    EveIndustryActivity.objects.get_or_create(
        id=MANUFACTURING,
        defaults={"name": "Manufacturing", "description": "Manufacturing"},
    )
    for type_id, (name, category, group, price, volume) in PARTS.items():
        seed_type(type_id, name, category, group, volume)
        EveMarketPrice.objects.update_or_create(
            eve_type_id=type_id,
            defaults={"adjusted_price": price, "average_price": price},
        )
        EveMarketItemHistory.objects.get_or_create(
            region_id=THE_FORGE,
            item_id=type_id,
            date=now.date() - timedelta(days=1),
            defaults={
                "average": price,
                "highest": price,
                "lowest": price,
                "order_count": 1,
                "volume": 1000,
            },
        )
    seed_recipe(EveType.objects.get(id=REGULATOR), {TRITANIUM: 100_000})
    # A run makes 100, more than ten Stabbers need.
    seed_recipe(EveType.objects.get(id=TOOL), {TRITANIUM: 1_250_000}, 100)

    for type_id, (name, price, sold, *materials) in SHIPS.items():
        ship = seed_type(type_id, name, 6, 419, 15_000)
        recipe = dict(zip((TRITANIUM, PYERITE, REGULATOR), materials))
        if name == "Stabber":
            recipe[TOOL] = 35
        seed_recipe(ship, recipe)
        EveMarketItemOrder.objects.create(
            location=market, item=ship, quantity=5, price=price
        )
        # Jita pays a tenth less, and its buyers a tenth less than that.
        EveMarketItemLocationPrice.objects.create(
            location=jita,
            item=ship,
            sell_price=price * 9 // 10,
            buy_price=price * 8 // 10,
        )
        EveMarketInferredSale.objects.create(
            location=market,
            item=ship,
            quantity=sold,
            price=price,
            inferred_at=now - timedelta(days=3),
            reason=EveMarketInferredSale.REASON_PARTIAL_FILL,
        )

    seed_recipe(
        EveType.objects.get(id=SABRE), {TRITANIUM: 1_000_000, REGULATOR: 20}
    )
    InventionOutcome.objects.create(
        source_type_id=16241,
        source_name="Thrasher Blueprint",
        source_kind=InventionOutcome.SOURCE_T1_BLUEPRINT,
        blueprint_type_id=SABRE + 2_000_000,
        product_type_id=SABRE,
        probability=0.3,
        runs=1,
        time_seconds=3600,
        materials=[[DATACORE, 8]],
    )
    InventionDecryptor.objects.create(
        type_id=DECRYPTOR,
        name="Accelerant Decryptor",
        probability_multiplier=1.2,
        runs_modifier=1,
        me_modifier=2,
        te_modifier=10,
    )


def seed_refiners(member: User, helper: User) -> None:
    """The member's skills cost them; the helper has the best and offers."""
    for user, levels in ((member, (3, 1, 0, 0)), (helper, (5, 5, 5, 5))):
        character = user_primary_character(user)
        EveCharacterSkill.objects.bulk_create(
            EveCharacterSkill(
                character=character,
                skill_id=skill_id,
                skill_level=level,
                skill_points=1,
            )
            for skill_id, level in zip(SKILL_IDS, levels)
        )
    RefiningHelper.objects.create(
        character=user_primary_character(helper), user=helper
    )


def seed_own(builder: User) -> None:
    """Copies and Tritanium of the builder's own; nobody else has any."""
    character = user_primary_character(builder)
    EveCharacterBlueprint.objects.bulk_create(
        EveCharacterBlueprint(
            item_id=990000000000 + number,
            character=character,
            type_id=SABRE + 2_000_000,
            location_id=1035000000004,
            location_flag="Hangar",
            material_efficiency=5,
            time_efficiency=14,
            quantity=-2,
            runs=10,
        )
        for number in range(3)
    )
    CharacterStock.objects.create(
        character=character,
        location_id=1035000000004,
        type_id=TRITANIUM,
        quantity=1_000_000,
    )
