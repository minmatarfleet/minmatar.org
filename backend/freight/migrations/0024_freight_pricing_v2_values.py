"""Freighter Pricing 2.0 values, set once. Chiefs edit them on the site after.

Freeform: 10M per cyno, 10M per highsec gate, 100M hauler pay, 1%
collateral (1% on a path through highsec gates too).

Standard (core, per-m³) routes by the jumps the freighter makes:

    1 jump   300 ISK/m³ + 1% collateral, 40M minimum
    2 jumps  400 ISK/m³ + 1% collateral, 60M minimum
    3 jumps  500 ISK/m³ + 1% collateral, 80M minimum

and alliance logistics at 0 ISK/m³, so it pays the minimum. Routes with
more jumps, fixed-fee routes and routes whose ends aren't in the delivery
bank keep their prices.
"""

import math
from collections import deque

from django.db import migrations

FREEFORM = {
    "cyno_fee_millions": 10,
    "highsec_gate_fee_millions": 10,
    "hauler_pay_millions": 100,
    "standard_collateral_modifier": 0.01,
    "highsec_collateral_modifier": 0.01,
}

# jumps -> (ISK per m³, minimum reward in millions)
ROUTE_TIERS = {1: (300, 40), 2: (400, 60), 3: (500, 80)}
ROUTE_COLLATERAL = 0.01
ALLIANCE_ISK_PER_M3 = 0

LY_IN_METRES = 9_460_730_472_580_800


def _highsec(system) -> bool:
    return system.security is not None and system.security >= 0.45


def _positioned(system) -> bool:
    return None not in (system.x, system.y, system.z)


def _ly(a, b) -> float:
    return math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) / LY_IN_METRES


def fewest_jumps(origin, destination, systems, reach):
    """Jump freighter jumps between two bank systems, or None.

    As the quote paths them: a highsec end is reached through its gate
    exit, and only the start may be highsec.
    """
    target = destination
    if _highsec(destination):
        target = systems.get(destination.gate_exit_system_id or 0)
        if target is None or _highsec(target):
            return None
    if not _positioned(origin) or not _positioned(target):
        return None
    if origin.solar_system_id == target.solar_system_id:
        return 0
    nodes = [s for s in systems.values() if _positioned(s) and not _highsec(s)]
    seen = {origin.solar_system_id: 0}
    queue = deque([origin])
    while queue:
        current = queue.popleft()
        for other in nodes:
            if other.solar_system_id in seen:
                continue
            if _ly(current, other) > reach:
                continue
            seen[other.solar_system_id] = seen[current.solar_system_id] + 1
            if other.solar_system_id == target.solar_system_id:
                return seen[other.solar_system_id]
            queue.append(other)
    return None


def set_values(apps, schema_editor):
    settings_model = apps.get_model("freight", "FreightPricingSettings")
    route_model = apps.get_model("freight", "EveFreightRoute")
    system_model = apps.get_model("freight", "FreightSystem")

    settings = settings_model.objects.order_by("pk").first()
    if settings is None:
        settings = settings_model.objects.create()
    # The old prices aren't kept: print them so the deploy log can restore.
    print(
        "\n  freight pricing before 2.0:",
        {name: getattr(settings, name) for name in FREEFORM},
    )
    for name, value in FREEFORM.items():
        setattr(settings, name, value)
    settings.save()

    reach = 5 * (1 + 0.2 * settings.jdc_level)
    systems = {
        system.solar_system_id: system
        for system in system_model.objects.filter(active=True)
    }
    for route in route_model.objects.filter(route_type="rate").select_related(
        "origin_location", "destination_location"
    ):
        if route.origin_location is None or route.destination_location is None:
            continue
        origin = systems.get(route.origin_location.solar_system_id)
        destination = systems.get(route.destination_location.solar_system_id)
        if origin is None or destination is None:
            continue
        jumps = fewest_jumps(origin, destination, systems, reach)
        tier = ROUTE_TIERS.get(jumps)
        if tier is None:
            continue
        print(
            f"  route {route.pk} ({jumps} jumps) before 2.0:",
            route.isk_per_m3,
            route.min_fee_millions,
            route.collateral_modifier,
            route.alliance_isk_per_m3,
        )
        route.isk_per_m3, route.min_fee_millions = tier
        route.collateral_modifier = ROUTE_COLLATERAL
        route.alliance_isk_per_m3 = ALLIANCE_ISK_PER_M3
        route.save(
            update_fields=[
                "isk_per_m3",
                "min_fee_millions",
                "collateral_modifier",
                "alliance_isk_per_m3",
            ]
        )


class Migration(migrations.Migration):

    dependencies = [
        ("freight", "0023_freight_express_comparisons"),
    ]

    operations = [
        # Prices only: going back leaves them, the old ones aren't kept.
        migrations.RunPython(set_values, migrations.RunPython.noop),
    ]
