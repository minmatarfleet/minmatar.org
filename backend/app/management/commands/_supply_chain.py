"""What the Supply Chain pages show (#4053): 25 ships, a component and a
mineral, how they moved in the last weeks, and who built a Vexor. The names are
EVE's; every figure is invented."""

from datetime import timedelta

from django.utils import timezone

from buyback.models import BuybackLedgerEntry
from eveonline.models import EveCharacterIndustryJob, EveLocation
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveType,
)
from industry.models import IndustryProduct
from industry.models.product import Strategy
from market.models import (
    EveMarketContract,
    EveMarketContractItem,
    EveMarketInferredSale,
)

VEXOR_ID = 626
VEXOR_BLUEPRINT_ID = 971
CONTRACT_ID = 4053_000

GROUPS = {
    "Battleship": (27, 6),
    "Cruiser": (26, 6),
    "Combat Battlecruiser": (419, 6),
    "Dreadnought": (485, 6),
    "Construction Components": (334, 17),
    "Mineral": (18, 4),
    "Cruiser Blueprint": (106, 9),
}
# type id, name, group, units sold on the market, units sold on contract, price
MOVED = (
    (644, "Typhoon", "Battleship", 65, 69, 160_000_000),
    (639, "Tempest", "Battleship", 20, 9, 170_000_000),
    (24694, "Maelstrom", "Battleship", 38, 12, 210_000_000),
    (642, "Apocalypse", "Battleship", 14, 30, 180_000_000),
    (24692, "Abaddon", "Battleship", 8, 10, 230_000_000),
    (645, "Dominix", "Battleship", 33, 0, 165_000_000),
    (643, "Armageddon", "Battleship", 6, 4, 175_000_000),
    (641, "Megathron", "Battleship", 5, 2, 176_000_000),
    (24702, "Hurricane", "Combat Battlecruiser", 110, 6, 55_000_000),
    (16231, "Cyclone", "Combat Battlecruiser", 41, 0, 50_000_000),
    (24698, "Drake", "Combat Battlecruiser", 22, 1, 52_000_000),
    (24700, "Myrmidon", "Combat Battlecruiser", 19, 0, 54_000_000),
    (24696, "Harbinger", "Combat Battlecruiser", 12, 0, 53_000_000),
    (VEXOR_ID, "Vexor", "Cruiser", 436, 8, 12_800_000),
    (622, "Stabber", "Cruiser", 80, 0, 11_000_000),
    (629, "Rupture", "Cruiser", 71, 2, 12_000_000),
    (631, "Scythe", "Cruiser", 30, 0, 10_000_000),
    (620, "Osprey", "Cruiser", 28, 0, 10_500_000),
    (621, "Caracal", "Cruiser", 90, 0, 11_500_000),
    (623, "Moa", "Cruiser", 15, 0, 11_800_000),
    (624, "Maller", "Cruiser", 13, 0, 11_700_000),
    (627, "Thorax", "Cruiser", 44, 0, 12_100_000),
    (19720, "Revelation", "Dreadnought", 0, 12, 3_500_000_000),
    (11530, "Plasma Thruster", "Construction Components", 900, 0, 90_000),
    (34, "Tritanium", "Mineral", 9_000_000, 0, 5),
)


def _type(type_id, name, group):
    group_id, category_id = GROUPS[group]
    category, _ = EveCategory.objects.get_or_create(
        id=category_id,
        defaults={"name": f"Category {category_id}", "published": True},
    )
    eve_group, _ = EveGroup.objects.get_or_create(
        id=group_id,
        defaults={
            "name": group,
            "published": True,
            "eve_category": category,
        },
    )
    return EveType.objects.get_or_create(
        id=type_id,
        defaults={"name": name, "eve_group": eve_group, "published": True},
    )[0]


def seed_supply_chain(builder) -> None:
    now = timezone.now()
    market = EveLocation.objects.create(
        location_id=1035000004053,
        location_name="Auga - E2E Supply Market",
        short_name="E2E Supply",
        solar_system_id=30002542,
        solar_system_name="Auga",
        is_structure=True,
        audience=EveLocation.AUDIENCE_PUBLIC,
    )
    types = {}
    for number, row in enumerate(MOVED):
        type_id, name, group, sold, contracted, price = row
        types[name] = eve_type = _type(type_id, name, group)
        EveMarketPrice.objects.get_or_create(
            eve_type=eve_type, defaults={"average_price": price}
        )
        EveMarketInferredSale.objects.bulk_create(
            EveMarketInferredSale(
                location=market,
                item=eve_type,
                quantity=max(1, sold // 12),
                price=price,
                inferred_at=now - timedelta(days=7 * week + 1),
                reason=EveMarketInferredSale.REASON_PARTIAL_FILL,
            )
            for week in range(12)
            if sold
        )
        if contracted:
            contract = EveMarketContract.objects.create(
                id=CONTRACT_ID + number,
                status="finished",
                title=name,
                price=price * contracted,
                issuer_external_id=1,
                completed_at=now - timedelta(days=9),
            )
            EveMarketContractItem.objects.create(
                contract=contract, type_id=type_id, quantity=contracted
            )
    blueprint = _type(
        VEXOR_BLUEPRINT_ID, "Vexor Blueprint", "Cruiser Blueprint"
    )
    # bulk_create skips save(), which reads blueprints from the ship data.
    IndustryProduct.objects.bulk_create(
        IndustryProduct(eve_type=eve_type, strategy=Strategy.IMPORTED)
        for eve_type in types.values()
    )

    EveIndustryActivityProduct.objects.create(
        eve_type=blueprint,
        activity_id=1,
        product_eve_type=types["Vexor"],
        quantity=1,
    )
    EveIndustryActivityMaterial.objects.create(
        eve_type=blueprint,
        activity_id=1,
        material_eve_type=types["Tritanium"],
        quantity=540_000,
    )
    end = now - timedelta(days=4)
    EveCharacterIndustryJob.objects.create(
        character=builder,
        job_id=4053,
        activity_id=1,
        blueprint_id=4053,
        blueprint_type_id=VEXOR_BLUEPRINT_ID,
        blueprint_location_id=1,
        facility_id=1,
        location_id=1,
        output_location_id=1,
        installer_id=builder.character_id,
        status="delivered",
        start_date=end - timedelta(hours=9),
        end_date=end,
        duration=32_400,
        runs=31,
    )
    BuybackLedgerEntry.objects.create(
        reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
        eve_type=types["Tritanium"],
        quantity=60_000_000,
        occurred_at=now - timedelta(days=12),
        source_id="e2e-supply-chain",
    )
