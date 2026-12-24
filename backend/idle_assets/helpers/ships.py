"""Which hulls matter for what, when each last flew with us, and where we want
it."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from django.db.models import Max, Q
from django.db.models.functions import Coalesce, Greatest

from fittings.models import EveDoctrine, EveDoctrineFitting
from fleets.models import (
    EveFleetInstanceMember,
    EveFleetInstanceMemberShipSnapshot,
)
from idle_assets.helpers.places import Stagings
from intel.capitals.constants import (
    CAPITAL_GROUP_IDS as ALL_CAPITAL_GROUP_IDS,
)

IDLE_AFTER = timedelta(days=90)
# Supercarriers and titans: only their pilot sees where one is.
SUPER_GROUP_IDS = frozenset({659, 30})
# Dreadnoughts, lancers too, carriers and force auxiliaries.
CAPITAL_GROUP_IDS = frozenset(ALL_CAPITAL_GROUP_IDS) - SUPER_GROUP_IDS
# Corvettes, capsules and shuttles: nothing to move or to sell.
WORTHLESS_GROUP_IDS = frozenset({237, 29, 31})


def last_flown(
    character_ids: Iterable[int] | None,
    type_ids: Iterable[int] | None = None,
    since: datetime | None = None,
) -> dict[tuple[int, int], datetime]:
    """(character, hull) -> when it was last seen in one of our fleets.
    None for every character."""
    members = EveFleetInstanceMember.objects.all()
    changes = EveFleetInstanceMemberShipSnapshot.objects.all()
    if character_ids is not None:
        ids = list(character_ids)
        members = members.filter(character_id__in=ids)
        changes = changes.filter(member__character_id__in=ids)
    if since is not None:
        members = members.filter(
            Q(join_time__gte=since) | Q(last_seen_at__gte=since)
        )
        changes = changes.filter(created_at__gte=since)
    if type_ids is not None:
        wanted = list(type_ids)
        members = members.filter(ship_type_id__in=wanted)
        changes = changes.filter(ship_type_id__in=wanted)
    out: dict[tuple[int, int], datetime] = {}
    for rows in (
        members.values_list("character_id", "ship_type_id").annotate(
            at=Max(
                Greatest("join_time", Coalesce("last_seen_at", "join_time"))
            )
        ),
        changes.values_list("member__character_id", "ship_type_id").annotate(
            at=Max("created_at")
        ),
    ):
        for character_id, type_id, at in rows:
            key = (character_id, type_id)
            out[key] = max(at, out.get(key, at))
    return out


@dataclass(frozen=True)
class DoctrineHulls:
    """The hulls of our doctrines, and which of them we fly at a location."""

    at: dict[int, frozenset[int]]

    def __contains__(self, type_id: int) -> bool:
        return type_id in self.at


def doctrine_hulls() -> DoctrineHulls:
    rows = list(
        EveDoctrineFitting.objects.filter(
            doctrine__deleted__isnull=True, fitting__deleted__isnull=True
        ).values_list("doctrine_id", "fitting__ship_id")
    )
    locations: dict[int, set[int]] = defaultdict(set)
    for (
        doctrine_id,
        location_id,
    ) in EveDoctrine.locations.through.objects.filter(
        evedoctrine_id__in={doctrine_id for doctrine_id, _ in rows}
    ).values_list(
        "evedoctrine_id", "evelocation_id"
    ):
        locations[doctrine_id].add(location_id)
    at: dict[int, set[int]] = defaultdict(set)
    for doctrine_id, type_id in rows:
        at[type_id] |= locations[doctrine_id]
    return DoctrineHulls(
        {type_id: frozenset(ids) for type_id, ids in at.items()}
    )


def destination(type_id: int, hulls: DoctrineHulls, stagings: Stagings):
    """Where we want this hull: the deployment its doctrine is flown at,
    else the home staging."""
    wanted = hulls.at.get(type_id, frozenset())
    for staging in stagings.deployments:
        if staging.location_id in wanted:
            return staging
    return stagings.home
