"""Seed Fritz's core freight routes, both directions, at the v2 rates.

A route is only made when both of its locations exist; otherwise it is
skipped, never failed. Existing routes on the same lane are updated in place.
Reversing leaves the routes alone: they were live data before this ran.
"""

from django.db import migrations

# Known location ids; a location not found by id is looked up by its system.
LOCATIONS = {
    "Jita": (60003760,),
    "Amamake": (1022167642188,),
    "Amo": (1040612763128,),
    "Basgerin": (1053977845857,),
    "Huola": (1043447911311,),
    "Auner": (1050827709022,),
    "Resbroko": (),
    "Assah": (60015176,),
}

# (a, b, alliance ISK/m³, public ISK/m³, minimum fee in millions, shadow)
CORE_ROUTES = (
    ("Jita", "Amamake", 250, 400, 25, False),
    ("Jita", "Auner", 250, 400, 25, False),
    ("Jita", "Resbroko", 250, 400, 25, False),
    ("Jita", "Basgerin", 250, 400, 25, False),
    ("Jita", "Huola", 300, 450, 25, False),
    ("Amamake", "Auner", 100, 150, 15, False),
    ("Amamake", "Amo", 100, 150, 15, False),
    ("Amamake", "Resbroko", 100, 150, 15, False),
    ("Amamake", "Huola", 100, 150, 15, False),
    ("Amamake", "Basgerin", 100, 150, 15, False),
    # The deployment lane: alliance only, so the shadow route hides it from
    # everyone else and the public rate never shows.
    ("Huola", "Assah", 160, 160, 25, True),
)

PUBLIC_COLLATERAL_MODIFIER = 0.01


def _find_location(EveLocation, system_name):
    live = EveLocation.objects.filter(deleted__isnull=True)
    for location_id in LOCATIONS.get(system_name, ()):
        location = live.filter(location_id=location_id).first()
        if location is not None:
            return location
    return (
        live.filter(solar_system_name=system_name, freight_active=True)
        .order_by("-is_structure", "location_id")
        .first()
    )


def seed_core_routes(apps, schema_editor):
    EveLocation = apps.get_model("eveonline", "EveLocation")
    EveFreightRoute = apps.get_model("freight", "EveFreightRoute")
    found = {name: _find_location(EveLocation, name) for name in LOCATIONS}
    for a, b, alliance_rate, public_rate, min_fee, shadow in CORE_ROUTES:
        if found[a] is None or found[b] is None:
            continue
        for origin, destination in (
            (found[a], found[b]),
            (found[b], found[a]),
        ):
            for location in (origin, destination):
                if not location.freight_active:
                    location.freight_active = True
                    location.save(update_fields=["freight_active"])
            route = (
                EveFreightRoute.objects.filter(
                    origin_location=origin, destination_location=destination
                )
                .order_by("-active", "id")
                .first()
            )
            if route is None:
                route = EveFreightRoute(
                    origin_location=origin, destination_location=destination
                )
            route.route_type = "rate"
            route.isk_per_m3 = public_rate
            route.alliance_isk_per_m3 = alliance_rate
            route.collateral_modifier = PUBLIC_COLLATERAL_MODIFIER
            route.min_fee_millions = min_fee
            route.max_m3 = None
            route.max_collateral = None
            route.active = True
            route.is_core = True
            route.shadow_contracts = shadow
            route.save()


class Migration(migrations.Migration):

    dependencies = [
        ("freight", "0020_seed_freight_pricing_v2"),
        ("eveonline", "0122_evelocation_deployment_campaign"),
    ]

    operations = [
        migrations.RunPython(seed_core_routes, migrations.RunPython.noop)
    ]
