"""A doctrine with a Navy variant, for tests: one hull of each kind."""

from eveuniverse.models import (
    EveCategory,
    EveDogmaAttribute,
    EveGroup,
    EveType,
    EveTypeDogmaAttribute,
)

from fittings.fleet_role import FleetRole
from fittings.helpers.doctrine_variants import (
    META_LEVEL_ID,
    META_LEVEL_PIRATE,
)
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting

# name: (type id, group id, group, pirate)
HULLS = {
    "Typhoon": (644, 27, "Battleship", False),
    "Typhoon Fleet Issue": (32311, 27, "Battleship", False),
    "Nestor": (33472, 27, "Battleship", True),
    "Augoror": (625, 26, "Cruiser", False),
    "Exequror": (634, 26, "Cruiser", False),
    "Maller": (624, 26, "Cruiser", False),
    "Guardian": (11987, 832, "Logistics", False),
    "Devoter": (12017, 894, "Heavy Interdiction Cruiser", False),
    "Loki": (29990, 963, "Strategic Cruiser", False),
}


def make_hull(name: str) -> EveType:
    type_id, group_id, group_name, pirate = HULLS[name]
    ships, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=group_id,
        defaults={
            "name": group_name,
            "published": True,
            "eve_category": ships,
        },
    )
    hull, _ = EveType.objects.get_or_create(
        id=type_id,
        defaults={"name": name, "published": True, "eve_group": group},
    )
    if pirate:
        meta_level, _ = EveDogmaAttribute.objects.get_or_create(
            id=META_LEVEL_ID, defaults={"name": "metaLevelOld"}
        )
        EveTypeDogmaAttribute.objects.get_or_create(
            eve_type=hull,
            eve_dogma_attribute=meta_level,
            defaults={"value": META_LEVEL_PIRATE},
        )
    return hull


def place(
    doctrine: EveDoctrine,
    name: str,
    role="primary",
    fleet_role="",
    variant="",
) -> EveFitting:
    """A fit of this hull in the doctrine."""
    hull = make_hull(name)
    fitting, _ = EveFitting.objects.get_or_create(
        name=f"[FL33T] {name}",
        defaults={
            "ship_id": hull.id,
            "eft_format": f"[{name}, [FL33T] {name}]",
            "description": "",
        },
    )
    EveDoctrineFitting.objects.create(
        doctrine=doctrine,
        fitting=fitting,
        role=role,
        fleet_role=fleet_role,
        variant=variant,
    )
    return fitting


def make_typhoons(**fields) -> tuple[EveDoctrine, dict[str, EveFitting]]:
    """(the doctrine, {hull: its fit}). Navy and Open unless told not to."""
    doctrine = EveDoctrine.objects.create(
        **{
            "name": "Typhoons",
            "type": "non_strategic",
            "description": "",
            "navy_variant": True,
            **fields,
        }
    )
    logi = FleetRole.REMOTE_REPAIR
    navy, open_ = ("navy", "open") if doctrine.navy_variant else ("", "")
    return doctrine, {
        "Typhoon": place(doctrine, "Typhoon", fleet_role=FleetRole.DAMAGE),
        "Typhoon Fleet Issue": place(
            doctrine, "Typhoon Fleet Issue", fleet_role=FleetRole.DAMAGE
        ),
        "Nestor": place(doctrine, "Nestor", "support", logi, open_),
        "Augoror": place(doctrine, "Augoror", "support", logi, navy),
        "Exequror": place(doctrine, "Exequror", "secondary", logi),
        "Guardian": place(doctrine, "Guardian", "support", logi, open_),
        "Devoter": place(
            doctrine, "Devoter", "utility", FleetRole.FLEET_DISRUPTION, open_
        ),
        "Maller": place(
            doctrine, "Maller", "utility", FleetRole.FLEET_DISRUPTION
        ),
    }
