"""Buyback: the stock to buy from, one purchase waiting, and a history (#3817).

Pilots, amounts and dates are invented; the items are as in the SDE.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.utils import timezone

from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackAcceptedItem,
    BuybackHangarSnapshot,
    BuybackPurchaseOrder,
    BuybackPurchaseOrderLine,
    EveBuybackSettings,
)
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)

AMO = 1035000000817
GUKARLA = 1_035_000_000_818
SELLERS = {
    99381701: "Sten Orlo",
    99381702: "Mira Tash",
    99381703: "Jorn Vask",
    99381704: "Ketta Rhul",
}
NANITES = 2463
ORE = (18, "Veldspar", 25, "Asteroid")
P1 = (1042, "Basic Commodities - Tier 1", 43, "Planetary Commodities")
P2 = (1034, "Refined Commodities - Tier 2", 43, "Planetary Commodities")
# type, name, m³, group, category, demand, on hand
STOCK = (
    (62516, "Compressed Veldspar", 0.001, ORE, "ore", "high", 900_000),
    (
        62517,
        "Compressed Veldspar II-Grade",
        0.001,
        ORE,
        "ore",
        "high",
        450_000,
    ),
    (62520, "Compressed Scordite", 0.0015, ORE, "ore", "low", 360_000),
    (2393, "Bacteria", 0.38, P1, "p1", "surplus", 100_000),
    (2396, "Biofuels", 0.38, P1, "p1", "surplus", 50_000),
    (NANITES, "Nanites", 1.5, P2, "p2", "high", 120_000),
    (2312, "Supertensile Plastics", 1.5, P2, "p2", "high", 80_000),
    (3725, "Livestock", 1.5, P2, "p2", "surplus", 60_000),
)
# What was ordered in the last 90 days that needs the items in demand.
SHIPS_ORDERED = (
    (24694, "Maelstrom", 400),
    (644, "Typhoon", 350),
    (24702, "Hurricane", 300),
    (587, "Rifter", 250),
    (22456, "Sabre", 40),
)
# Nanites also went into something that isn't a ship.
MODULES_ORDERED = ((2048, "Damage Control II", 500),)
# Jita prices of the planetary goods. Livestock has none, so it can't be priced.
PRICES = {2393: 500, 2396: 600, NANITES: 10_000, 2312: 9_000.5}
# Finished sales, so History has a second page.
FINISHED_SALES = 52


def seed_buyback(coordinator: User, buyer: User, buyer_character_id: int):
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import (
        EveCategory,
        EveGroup,
        EveMarketPrice,
        EveType,
    )

    now = timezone.now()
    for _, _, _, group, _, _, _ in STOCK:
        category, _ = EveCategory.objects.get_or_create(
            id=group[2], defaults={"name": group[3], "published": True}
        )
        EveGroup.objects.get_or_create(
            id=group[0],
            defaults={
                "name": group[1],
                "eve_category": category,
                "published": True,
            },
        )
    for type_id, name, volume, group, category, demand, quantity in STOCK:
        EveType.objects.get_or_create(
            id=type_id,
            defaults={
                "name": name,
                "eve_group_id": group[0],
                "volume": volume,
                "published": True,
            },
        )
        ordered = SHIPS_ORDERED if demand != "surplus" else ()
        if type_id == NANITES:
            ordered = MODULES_ORDERED + SHIPS_ORDERED[:1]
        BuybackAcceptedItem.objects.update_or_create(
            eve_type_id=type_id,
            defaults={
                "category": category,
                "demand_status": demand,
                "demand_products": [
                    {
                        "type_id": product_id,
                        "name": product,
                        "quantity": count,
                        "is_ship": product_id != 2048,
                    }
                    for product_id, product, count in ordered
                ],
                "stockpile_quantity": quantity,
                "metrics_updated_at": now,
            },
        )
        if type_id in PRICES:
            EveMarketPrice.objects.update_or_create(
                eve_type_id=type_id,
                defaults={"average_price": PRICES[type_id]},
            )
    BuybackHangarSnapshot.objects.create(
        taken_at=now, quantities={str(row[0]): row[-1] for row in STOCK}
    )

    settings = EveBuybackSettings.load()
    settings.location = EveLocation.objects.create(
        location_id=AMO,
        location_name="Amo - E2E Ore Reprocessing",
        short_name="Amo",
        solar_system_id=30002526,
        solar_system_name="Amo",
        is_structure=True,
        type_id=35835,
    )
    settings.save()
    settings.extra_locations.set(
        [
            EveLocation.objects.create(
                location_id=GUKARLA,
                location_name="Gukarla - E2E Freeport of the Republic Fleet",
                short_name="Gukarla",
                solar_system_id=30002514,
                solar_system_name="Gukarla",
                is_structure=True,
                type_id=35826,
            )
        ]
    )
    settings.coordinators.add(coordinator)

    corporation, _ = EveCorporation.objects.get_or_create(
        corporation_id=BUYBACK_CORPORATION_ID,
        defaults={"name": "Minmatar Extraction Company", "ticker": "M-EXC"},
    )
    for character_id, name in SELLERS.items():
        EveCharacter.objects.create(
            character_id=character_id, character_name=name
        )
    sellers = list(SELLERS)

    def contract(index, days, status, volume, price, **parties):
        issued = now - timedelta(days=days)
        finished = status == "finished"
        return EveCorporationContract(
            contract_id=381700 + index,
            corporation=corporation,
            type=BUYBACK_CONTRACT_TYPE,
            status=status,
            start_location_id=AMO,
            volume=volume,
            price=price,
            date_issued=issued,
            date_completed=issued + timedelta(hours=18) if finished else None,
            **{
                "issuer_id": sellers[index % len(sellers)],
                "assignee_id": BUYBACK_CORPORATION_ID,
                "acceptor_id": sellers[1] if finished else None,
                **parties,
            },
        )

    EveCorporationContract.objects.bulk_create(
        [
            contract(1, 1, "outstanding", 28_840, 412_431_200),
            contract(2, 2, "outstanding", 86_800, 1_240_431_200),
            contract(
                3,
                1,
                "finished",
                5_540,
                152_000_000,
                issuer_id=sellers[1],
                issuer_corporation_id=BUYBACK_CORPORATION_ID,
                assignee_id=sellers[0],
                acceptor_id=sellers[0],
            ),
            *(
                contract(
                    10 + index,
                    3 + index,
                    "finished",
                    3_360 + index * 1_000,
                    48_431_200 + index * 9_000_000,
                )
                for index in range(FINISHED_SALES)
            ),
        ]
    )

    # Two, so a test can cancel one and leave the other.
    for total, quantity in ((184_200_000, 6_000), (92_100_000, 3_000)):
        order = BuybackPurchaseOrder.objects.create(
            created_by=buyer,
            character_id=buyer_character_id,
            character_name="Arda Vell",
            paste=f"Nanites\t{quantity}",
            contract_total=total,
            sell_price_basis="jita_split",
            sell_markup=0,
        )
        BuybackPurchaseOrderLine.objects.create(
            order=order,
            eve_type_id=NANITES,
            name="Nanites",
            quantity=quantity,
            unit_price=Decimal(total) / quantity,
            line_total=Decimal(total),
        )
