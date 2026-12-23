"""What can move, where to, in what, and how much room is left."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

from django.contrib.auth.models import User
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone
from eveuniverse.models import EveSolarSystem, EveType, EveTypeDogmaAttribute

from eveonline.character_sync import ASSETS
from eveonline.helpers.universe import type_ids_by_name
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSyncState,
    EveLocation,
)
from fittings.eft import item_quantities
from fittings.models import EveDoctrineFitting
from freight.models import (
    FreightSettings,
    ShipBooking,
    ShipBookingItem,
    ShipHauler,
    ShipRun,
)
from groups.features.registry import FEATURE_DEFINITIONS
from groups.helpers.feature_access import can_use_feature
from market.helpers.pricing import get_prices_by_type_id

FEATURE = "freight.ships"
# Carriers, dreadnoughts and force auxiliaries: capitals with a ship bay
# that members fly. Supercarriers and titans stay out of a public offer.
CAPITAL_GROUP_IDS = (547, 485, 1538)
SHIP_BAY_ATTRIBUTE_ID = 908
# Capitals can't enter high security space (0.45 rounds to 0.5).
HIGH_SECURITY = 0.45
# Assets the site hasn't read for this long say nothing about today.
ASSETS_STALE_AFTER = timedelta(days=7)


def can_see_ships(user) -> bool:
    return can_use_feature(user, FEATURE)


def pilots_given_ships(among: Iterable[int] | None = None) -> set[int]:
    """User ids whose group or affiliation is wired to Ships, in one query.

    ``can_see_ships`` decides for one pilot; superusers pass it too.
    """
    denied = FEATURE_DEFINITIONS[FEATURE].deny_community_statuses
    users = User.objects.filter(
        Q(groups__pilotfeature__code=FEATURE)
        | Q(useraffiliation__affiliation__pilotfeature__code=FEATURE),
        is_active=True,
    ).exclude(community_status__status__in=denied)
    if among is not None:
        users = users.filter(pk__in=among)
    return set(users.values_list("pk", flat=True))


def today() -> date:
    """The EVE day."""
    return timezone.now().date()


def send_by(run: ShipRun) -> date:
    """The last day to send the contract: the day before the run leaves."""
    return run.leaves_on - timedelta(days=1)


def due_on(run: ShipRun, settings: FreightSettings) -> date:
    return run.leaves_on + timedelta(days=settings.ships_deliver_days)


# Places


@dataclass(frozen=True)
class Place:
    location_id: int
    name: str
    is_staging: bool
    is_deployment: bool


def places() -> dict[int, Place]:
    """Freight locations a capital can reach, by what pilots call them. The
    system's name, or the short name where a system has two of them."""
    rows = list(
        EveLocation.objects.filter(freight_active=True).order_by(
            "solar_system_name", "location_name"
        )
    )
    reachable = set(
        EveSolarSystem.objects.filter(
            id__in={row.solar_system_id for row in rows},
            security_status__lt=HIGH_SECURITY,
        ).values_list("id", flat=True)
    )
    rows = [row for row in rows if row.solar_system_id in reachable]
    per_system: dict[int, int] = defaultdict(int)
    for row in rows:
        per_system[row.solar_system_id] += 1
    return {
        row.location_id: Place(
            location_id=row.location_id,
            name=(
                row.solar_system_name
                if per_system[row.solar_system_id] == 1 or row.staging_active
                else row.short_name or row.location_name
            ),
            is_staging=row.staging_active,
            is_deployment=row.deployment_active,
        )
        for row in rows
    }


def routes(
    found: dict[int, Place] | None = None,
) -> list[tuple[Place, Place]]:
    """Every route to and from staging, the deployment's first."""
    found = places() if found is None else found
    homes = [place for place in found.values() if place.is_staging]
    out = [
        (home, place)
        for home in homes
        for place in found.values()
        if place.location_id != home.location_id
    ]
    out.sort(key=lambda pair: (not pair[1].is_deployment, pair[1].name))
    return out + [(place, home) for home, place in out]


def is_route(origin_id: int, destination_id: int) -> bool:
    return any(
        origin.location_id == origin_id
        and destination.location_id == destination_id
        for origin, destination in routes()
    )


# Pilots' ships


@dataclass(frozen=True)
class Ship:
    item_id: int
    type_id: int
    name: str
    character_pk: int
    character_id: int
    character_name: str
    location_id: int
    value: int
    m3: int
    fee: int


def assets_seen(user) -> bool:
    """Whether the site has read any of the pilot's assets lately."""
    return EveCharacterSyncState.objects.filter(
        character__user=user,
        section=ASSETS,
        synced_at__gte=timezone.now() - ASSETS_STALE_AFTER,
    ).exists()


def _doctrine_fits(type_ids: set[int] | None = None) -> dict[int, list[str]]:
    """Hull -> the doctrine fits on it."""
    rows = EveDoctrineFitting.objects.filter(
        doctrine__deleted__isnull=True, fitting__deleted__isnull=True
    )
    if type_ids is not None:
        rows = rows.filter(fitting__ship_id__in=type_ids)
    fits: dict[int, dict[int, str]] = defaultdict(dict)
    for fitting_id, ship_id, eft in rows.values_list(
        "fitting_id", "fitting__ship_id", "fitting__eft_format"
    ):
        fits[ship_id][fitting_id] = eft
    return {ship_id: list(by_id.values()) for ship_id, by_id in fits.items()}


def hull_values(fits: dict[int, list[str]]) -> dict[int, int]:
    """Hull -> what its dearest doctrine fit costs. Assets give the hull
    alone, and guessing low would let a hauler over their limit."""
    counted = {
        ship_id: [item_quantities(eft) for eft in efts]
        for ship_id, efts in fits.items()
    }
    names = {
        name for items in counted.values() for fit in items for name in fit
    }
    ids = type_ids_by_name(names, case_insensitive=True)
    prices = get_prices_by_type_id([*{*ids.values(), *fits}])
    return {
        ship_id: max(
            [
                prices.get(ship_id, 0),
                *(
                    sum(
                        prices.get(ids.get(name, 0), 0) * quantity
                        for name, quantity in fit.items()
                    )
                    for fit in items
                ),
            ]
        )
        for ship_id, items in counted.items()
    }


def pilot_ships(
    user, settings: FreightSettings, item_ids: Iterable[int] | None = None
) -> list[Ship]:
    """The pilot's doctrine ships that no booking holds, dearest first."""
    assets = EveCharacterAsset.objects.filter(
        character__user=user, item_id__isnull=False
    )
    if item_ids is not None:
        assets = assets.filter(item_id__in=list(item_ids))
    rows = list(
        assets.values_list(
            "item_id",
            "type_id",
            "type_name",
            "location_id",
            "character_id",
            "character__character_id",
            "character__character_name",
        )
    )
    if not rows:
        return []
    fits = _doctrine_fits({row[1] for row in rows})
    booked = set(
        ShipBookingItem.objects.filter(
            booking__pilot=user, booking__status__in=ShipBooking.HOLDING
        ).values_list("item_id", flat=True)
    )
    rows = [row for row in rows if row[1] in fits and row[0] not in booked]
    if not rows:
        return []
    values = hull_values(
        {type_id: fits[type_id] for type_id in {row[1] for row in rows}}
    )
    volumes = dict(
        EveType.objects.filter(id__in=values).values_list("id", "volume")
    )
    # A capital doesn't fit in another one's bay in any useful number, and
    # its own hull is what hauls.
    capitals = set(
        EveType.objects.filter(
            id__in=values, eve_group_id__in=CAPITAL_GROUP_IDS
        ).values_list("id", flat=True)
    )
    ships = [
        Ship(
            item_id=item_id,
            type_id=type_id,
            name=name,
            character_pk=character_pk,
            character_id=character_id,
            character_name=character_name,
            location_id=location_id,
            value=values[type_id],
            m3=int(volumes.get(type_id) or 0),
            fee=int(volumes.get(type_id) or 0) * settings.ships_fee_per_m3,
        )
        for (
            item_id,
            type_id,
            name,
            location_id,
            character_pk,
            character_id,
            character_name,
        ) in rows
        # Without a price or a size it would slip under the limits.
        if type_id not in capitals
        and volumes.get(type_id)
        and values[type_id] > 0
    ]
    ships.sort(key=lambda ship: (-ship.value, ship.name, ship.item_id))
    return ships


# Capitals


@dataclass(frozen=True)
class Capital:
    type_id: int
    name: str
    bay_m3: int
    character_pk: int
    character_id: int
    character_name: str


def _bays(type_ids) -> dict[int, int]:
    return {
        type_id: int(value or 0)
        for type_id, value in EveTypeDogmaAttribute.objects.filter(
            eve_type_id__in=type_ids,
            eve_dogma_attribute_id=SHIP_BAY_ATTRIBUTE_ID,
        ).values_list("eve_type_id", "value")
    }


def capital_type_ids() -> list[int]:
    return list(
        EveType.objects.filter(
            eve_group_id__in=CAPITAL_GROUP_IDS, published=True
        ).values_list("id", flat=True)
    )


def pilot_capitals(user) -> list[Capital]:
    """Each kind of capital on each of the pilot's characters."""
    rows = set(
        EveCharacterAsset.objects.filter(
            character__user=user, type_id__in=capital_type_ids()
        ).values_list(
            "type_id",
            "type_name",
            "character_id",
            "character__character_id",
            "character__character_name",
        )
    )
    bays = _bays({row[0] for row in rows})
    capitals = [
        Capital(
            type_id=type_id,
            name=name,
            bay_m3=bays[type_id],
            character_pk=character_pk,
            character_id=character_id,
            character_name=character_name,
        )
        for type_id, name, character_pk, character_id, character_name in rows
        if bays.get(type_id)
    ]
    capitals.sort(key=lambda row: (row.character_name, row.name))
    return capitals


def capital_owner_ids(user_ids: Iterable[int]) -> set[int]:
    return set(
        EveCharacter.objects.filter(
            user_id__in=list(user_ids),
            evecharacterasset__type_id__in=capital_type_ids(),
        ).values_list("user_id", flat=True)
    )


# Room


# ShipBooking.held_value, in the database.
HELD_VALUE = Greatest("value", Coalesce("contents_value", 0))


def locked_settings() -> FreightSettings:
    """The lock every change that holds or frees room takes first."""
    row = FreightSettings.load()
    return FreightSettings.objects.select_for_update().get(pk=row.pk)


def value_on_the_way() -> int:
    """ISK of every booked ship that isn't delivered yet."""
    return (
        ShipBooking.objects.filter(status__in=ShipBooking.HOLDING).aggregate(
            total=Sum(HELD_VALUE)
        )["total"]
        or 0
    )


def program_room(settings: FreightSettings) -> int:
    return max(settings.ships_program_limit - value_on_the_way(), 0)


def hauler_limit(hauler: ShipHauler, settings: FreightSettings) -> int:
    if hauler.max_value is None:
        return settings.ships_hauler_limit
    return hauler.max_value


@dataclass(frozen=True)
class Load:
    """What a run holds."""

    value: int = 0
    m3: int = 0
    fee: int = 0
    pilots: int = 0


def loads(run_ids: Iterable[int]) -> dict[int, Load]:
    rows = (
        ShipBooking.objects.filter(
            run_id__in=list(run_ids),
            status__in=(*ShipBooking.HOLDING, ShipBooking.Status.DELIVERED),
        )
        .values("run_id")
        .annotate(
            value=Sum(HELD_VALUE, filter=Q(status__in=ShipBooking.HOLDING)),
            m3=Sum("m3", filter=Q(status__in=ShipBooking.HOLDING)),
            fees=Sum("fee"),
            pilots=Count("pk"),
        )
    )
    return {
        row["run_id"]: Load(
            row["value"] or 0, row["m3"] or 0, row["fees"] or 0, row["pilots"]
        )
        for row in rows
    }


def delivered_counts(hauler_ids: Iterable[int]) -> dict[int, int]:
    """Hauler -> ships delivered so far."""
    return dict(
        ShipBookingItem.objects.filter(
            booking__status=ShipBooking.Status.DELIVERED,
            booking__run__hauler_id__in=list(hauler_ids),
        )
        .values("booking__run__hauler_id")
        .annotate(total=Count("pk"))
        .values_list("booking__run__hauler_id", "total")
    )


def open_runs() -> list[ShipRun]:
    """Runs a pilot can still book today: the contract has to be sent the
    day before the capital leaves, and the hauler still sees Ships."""
    runs = list(
        ShipRun.objects.filter(
            status=ShipRun.Status.OPEN,
            leaves_on__gt=today(),
            hauler__status=ShipHauler.Status.APPROVED,
        )
        .select_related("hauler__user", "character")
        .order_by("leaves_on", "pk")
    )
    given = pilots_given_ships({run.hauler.user_id for run in runs})
    return [
        run
        for run in runs
        if run.hauler.user_id in given or can_see_ships(run.hauler.user)
    ]


def contract_title(character_name: str, destination: str) -> str:
    """The ships' new name and the contract's description."""
    return f"{character_name} - {destination}"
