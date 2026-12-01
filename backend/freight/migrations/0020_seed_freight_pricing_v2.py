"""Seed freight pricing v2: settings, delivery systems, blocked stations
and the corporations that get corporation service.

Every step is idempotent and reversible. Systems and coordinates come from
the database where they exist; ``manage.py sync_freight_systems`` fills the
rest from ESI after migrating.
"""

from django.db import migrations

STATION_GROUP_ID = 15

BLOCKED_STATION_TYPES = (
    ("Amarr Industrial Station", "Kickout, down"),
    ("Minmatar Research Station", "Kickout, horizontal"),
    ("Minmatar Station", "Kickout, horizontal"),
    ("Gallente Industrial Station", "Kickout, horizontal"),
    ("Sisters of EVE Industrial Station", "Kickout, horizontal"),
    ("Minmatar Hub", "Kickout, horizontal"),
    ("Minmatar Trade Post", "Kickout, horizontal"),
)

# (id, name, security, region, x, y, z, source, gate_exit_id, gate_jumps)
# Static universe data from ESI, so a fresh database can quote the hubs
# and the lanes in the pricing worked example without a sync first.
SEED_SYSTEMS = (
    (
        30000142,
        "Jita",
        0.9459,
        "The Forge",
        -1.29064861735e17,
        6.075530691e16,
        1.1746922706e17,
        "hub",
        30002647,
        3,
    ),
    (
        30002053,
        "Hek",
        0.8,
        "Metropolis",
        -1.29897345751e17,
        4.32946698606e16,
        5.59695715546e16,
        "hub",
        30002723,
        1,
    ),
    (
        30002510,
        "Rens",
        0.8946,
        "Heimatar",
        -9.9122341091e16,
        4.03351006315e16,
        -2.86772881958e15,
        "hub",
        30002537,
        3,
    ),
    # Gate exits for Jita and Hek, and the cyno midpoints and freight
    # ends outside the Amarr/Minmatar warzone.
    (
        30002647,
        "Ignoitton",
        0.4388,
        "Sinq Laison",
        -1.6066606032197814e17,
        4.191876993624539e16,
        7.83145444425186e16,
        "manual",
        None,
        None,
    ),
    (
        30002723,
        "Otou",
        0.3336,
        "Sinq Laison",
        -1.4137401314934779e17,
        2.3656931935662944e16,
        7.170180751798041e16,
        "manual",
        None,
        None,
    ),
    (
        30002686,
        "Olettiers",
        0.4348,
        "Sinq Laison",
        -1.590026813653489e17,
        3.169918526949557e16,
        6.1646045360416776e16,
        "manual",
        None,
        None,
    ),
    (
        30002666,
        "Basgerin",
        0.3787,
        "Sinq Laison",
        -1.603882811860188e17,
        1.3825488156568374e16,
        1.4775046345159974e16,
        "manual",
        None,
        None,
    ),
    (
        30000075,
        "Assah",
        0.2978,
        "Derelik",
        -1.15655018403e17,
        7.41121459866e16,
        -1.03188394071e17,
        "manual",
        None,
        None,
    ),
    (
        30002537,
        "Amamake",
        0.4388,
        "Heimatar",
        -1.24292266288e17,
        4.41943641937e16,
        6.11039243359e15,
        "warzone",
        None,
        None,
    ),
    (
        30003067,
        "Huola",
        0.3702,
        "The Bleak Lands",
        -1.3965828300036011e17,
        4.700036988383117e16,
        -3.5883792461355764e16,
        "warzone",
        None,
        None,
    ),
    (
        30002059,
        "Auner",
        0.4075,
        "Metropolis",
        -1.3657098985978893e17,
        3.155321772444693e16,
        4.383416636241664e16,
        "warzone",
        None,
        None,
    ),
    (
        30002056,
        "Resbroko",
        0.4379,
        "Metropolis",
        -1.3133428152158944e17,
        3.02084563495823e16,
        4.386313387504264e16,
        "warzone",
        None,
        None,
    ),
    (
        30002055,
        "Amo",
        0.4744,
        "Metropolis",
        -1.30653318749e17,
        3.21759799364e16,
        4.90797838201e16,
        "warzone",
        None,
        None,
    ),
)
SEED_SYSTEM_IDS = tuple(row[0] for row in SEED_SYSTEMS)

# Corporation service (at cost). Looked up by name; a corporation the
# database doesn't know yet is left for a freight manager to add.
SERVICE_CORPORATIONS = ("Rattini Tribe", "Minmatar Fleet Holdings")


def _system_details(EveSolarSystem, system_id):
    system = (
        EveSolarSystem.objects.filter(id=system_id)
        .select_related("eve_constellation__eve_region")
        .first()
    )
    if system is None:
        return {}
    details = {"security": system.security_status}
    if None not in (system.position_x, system.position_y, system.position_z):
        details.update(
            x=system.position_x, y=system.position_y, z=system.position_z
        )
    region = getattr(
        getattr(system, "eve_constellation", None), "eve_region", None
    )
    if region is not None:
        details["region_name"] = region.name
    return details


def seed(apps, schema_editor):
    Settings = apps.get_model("freight", "FreightPricingSettings")
    FreightSystem = apps.get_model("freight", "FreightSystem")
    Blocked = apps.get_model("freight", "FreightBlockedStationType")
    FeedMonitoredSystem = apps.get_model("feed", "FeedMonitoredSystem")
    EveSolarSystem = apps.get_model("eveuniverse", "EveSolarSystem")
    EveType = apps.get_model("eveuniverse", "EveType")
    EveCorporation = apps.get_model("eveonline", "EveCorporation")
    ServiceCorporation = apps.get_model("freight", "FreightServiceCorporation")

    if not Settings.objects.exists():
        Settings.objects.create()

    for name in SERVICE_CORPORATIONS:
        corporation = EveCorporation.objects.filter(name=name).first()
        if corporation is not None:
            ServiceCorporation.objects.get_or_create(
                corporation_id=corporation.corporation_id,
                defaults={
                    "name": corporation.name,
                    "ticker": corporation.ticker or "",
                },
            )

    for name, note in BLOCKED_STATION_TYPES:
        eve_type = EveType.objects.filter(
            name=name, eve_group_id=STATION_GROUP_ID
        ).first()
        row, _ = Blocked.objects.get_or_create(
            name=name, defaults={"note": note}
        )
        if row.type_id is None and eve_type is not None:
            row.type_id = eve_type.id
            row.save(update_fields=["type_id"])

    for (
        system_id,
        name,
        security,
        region,
        x,
        y,
        z,
        source,
        exit_id,
        jumps,
    ) in SEED_SYSTEMS:
        FreightSystem.objects.get_or_create(
            solar_system_id=system_id,
            defaults={
                "name": name,
                "security": security,
                "region_name": region,
                "x": x,
                "y": y,
                "z": z,
                "source": source,
                "gate_exit_system_id": exit_id,
                "gate_jumps": jumps,
            },
        )

    for feed_system in FeedMonitoredSystem.objects.filter(source="fw_warzone"):
        row, created = FreightSystem.objects.get_or_create(
            solar_system_id=feed_system.solar_system_id,
            defaults={"name": feed_system.name, "source": "warzone"},
        )
        if not created:
            continue
        details = _system_details(EveSolarSystem, row.solar_system_id)
        if details:
            for field, value in details.items():
                setattr(row, field, value)
            row.save()


def unseed(apps, schema_editor):
    apps.get_model("freight", "FreightSystem").objects.all().delete()
    apps.get_model("freight", "FreightServiceCorporation").objects.filter(
        name__in=SERVICE_CORPORATIONS
    ).delete()
    apps.get_model("freight", "FreightBlockedStationType").objects.filter(
        name__in=[name for name, _ in BLOCKED_STATION_TYPES]
    ).delete()
    apps.get_model("freight", "FreightPricingSettings").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("freight", "0019_freight_pricing_v2"),
        ("feed", "0021_theaters"),
        ("eveuniverse", "0012_alter_evebloodline_eve_ship_type"),
        ("eveonline", "0122_evelocation_deployment_campaign"),
    ]

    operations = [migrations.RunPython(seed, unseed)]
