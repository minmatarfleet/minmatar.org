"""Ships tab data for the e2e site (#3883), called by seed_e2e.

A deployment beside the test staging, a doctrine ship of the member's in staging,
and the fleet commander's capital leaving for the deployment. Both are Ships
Testers.
"""

from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveGroup,
    EveRegion,
    EveSolarSystem,
    EveType,
)

from eveonline.helpers.characters import user_primary_character
from eveonline.models import (
    EveCharacterAsset,
    EveCharacterSyncState,
    EveLocation,
)
from fittings.models import EveDoctrineFitting
from freight.models import ShipHauler, ShipRun
from freight.ships import rules

LOW_SEC = 0.3
DEPLOYMENT_ID = 1035000000012
DEPLOYMENT_SYSTEM = (30003068, "Kourmonen")
NIDHOGGUR = 24483


def _low_sec(system_id: int, name: str) -> None:
    region, _ = EveRegion.objects.get_or_create(
        id=10000038, defaults={"name": "The Bleak Lands"}
    )
    constellation, _ = EveConstellation.objects.get_or_create(
        id=20000448, defaults={"name": "Sasen", "eve_region": region}
    )
    EveSolarSystem.objects.update_or_create(
        id=system_id,
        defaults={
            "name": name,
            "security_status": LOW_SEC,
            "eve_constellation": constellation,
        },
    )


def seed_ship_hauling(member: User, hauler: User) -> None:
    # sync_pilot_features wires the group to freight.ships afterwards.
    testers, _ = Group.objects.get_or_create(name="Ships Testers")
    testers.user_set.add(member, hauler)

    staging = EveLocation.objects.get(staging_active=True)
    _low_sec(staging.solar_system_id, staging.solar_system_name)
    system_id, name = DEPLOYMENT_SYSTEM
    _low_sec(system_id, name)
    deployment = EveLocation.objects.create(
        location_id=DEPLOYMENT_ID,
        location_name=f"{name} - E2E Keepstar",
        short_name=name,
        solar_system_id=system_id,
        solar_system_name=name,
        is_structure=True,
        freight_active=True,
    )

    ship_id = EveDoctrineFitting.objects.get(
        doctrine__name="Rail Links"
    ).fitting.ship_id
    category, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=1201,
        defaults={
            "name": "Attack Battlecruiser",
            "eve_category": category,
            "published": True,
        },
    )
    ship, _ = EveType.objects.get_or_create(
        id=ship_id,
        defaults={
            "name": "Brutix Navy Issue",
            "eve_group": group,
            "published": True,
        },
    )
    EveType.objects.filter(pk=ship.pk).update(volume=270_000)

    pilot = user_primary_character(member)
    EveCharacterAsset.objects.create(
        character=pilot,
        type_id=ship_id,
        type_name=ship.name,
        location_id=staging.location_id,
        location_name=staging.location_name,
        item_id=3883001,
    )
    EveCharacterSyncState.objects.update_or_create(
        character=pilot,
        section="assets",
        defaults={
            "synced_at": timezone.now(),
            "next_due_at": timezone.now() + timedelta(days=1),
        },
    )
    ShipRun.objects.create(
        hauler=ShipHauler.objects.create(
            user=hauler, status=ShipHauler.Status.APPROVED
        ),
        character=user_primary_character(hauler),
        ship_type_id=NIDHOGGUR,
        ship_name="Nidhoggur",
        bay_m3=1_000_000,
        origin=staging,
        destination=deployment,
        leaves_on=rules.today() + timedelta(days=4),
        status=ShipRun.Status.OPEN,
    )
