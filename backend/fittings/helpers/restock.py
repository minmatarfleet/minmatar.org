"""What a pilot's doctrine ships at a deployment are short of.

Compares what is inside each ship (``fittings.helpers.deployed_ships``) with
the doctrine fit it is closest to. It is a hint for the pilot, so it stays
quiet when unsure:

- A sibling (another meta level or faction) counts as the item itself. Ammo,
  drones and rigs must also be the same kind: EMP isn't Fusion.
- A fitted module may sit in the hold instead, as it does after a refit.
- Of the cargo, only what gets used up counts (paste, ammo, drones), and only
  below half of what the fit carries. Spare modules, scripts and depots for
  refits are left out: they would bury the rest of the list.
- A ship too far from every fit is somebody's own fit, and is left alone.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Iterable, Optional

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.character_sync import ASSETS
from eveonline.models import EveCharacterSyncState
from fittings.eft import fitted_modules, parse_eft_items
from fittings.helpers.doctrine_places import place_name
from fittings.helpers.module_substitutions import (
    family_words,
    types_are_variants,
)
from fittings.models import DeployedShip, EveDoctrineFitting
from groups.helpers.feature_access import feature_batch
from structures.stagings import stagings_for

# How much of a fit's modules a ship must hold to be taken for that fit.
SAME_FIT = 0.7
# Assets older than this say nothing about the ship today (they sync at
# least every three days).
STALE_AFTER = timedelta(days=7)
MODULE_CATEGORY = 7
DEPLOYABLE_CATEGORY = 22
# "EMP S" isn't "EMP M", and a Cap Booster 400 isn't an 800.
_SIZE_OR_NUMBER = re.compile(r"\b(?:XL|[SML]|\d+)\b")


@dataclass
class ShortShip:
    """Ships of one hull and pilot that need the same things."""

    hull: str
    pilot: str
    # {item: units each of them needs}, fitted modules first.
    needs: dict[str, int]
    count: int = 1


@dataclass
class Restock:
    """What one pilot's ships at one deployment are short of."""

    user_id: int
    location_id: int
    campaign_id: int | None
    place: str
    ships: list[ShortShip] = field(default_factory=list)

    def total(self) -> dict[str, int]:
        units: Counter = Counter()
        for ship in self.ships:
            for name, needed in ship.needs.items():
                units[name] += needed * ship.count
        return dict(units)


@dataclass
class _Fit:
    fitted: Counter
    carried: Counter


def _is_used_up(eve_type: EveType) -> bool:
    """Whether flying the ship uses this up. Refit gear and scripts stay."""
    group = eve_type.eve_group
    return group.eve_category_id not in (
        MODULE_CATEGORY,
        DEPLOYABLE_CATEGORY,
    ) and not group.name.endswith(" Script")


def _fits(
    location_ids: Iterable[int],
) -> tuple[dict[tuple[int, int], list[_Fit]], dict[str, EveType]]:
    """{(location, hull): the doctrine fits}, and the types they name."""
    efts: dict[int, str] = {}
    keys: dict[tuple[int, int], set[int]] = defaultdict(set)
    for (
        location_id,
        ship_id,
        fitting_id,
        eft,
    ) in EveDoctrineFitting.objects.filter(
        doctrine__locations__location_id__in=location_ids,
        doctrine__deleted__isnull=True,
        fitting__deleted__isnull=True,
    ).values_list(
        "doctrine__locations__location_id",
        "fitting__ship_id",
        "fitting_id",
        "fitting__eft_format",
    ):
        efts[fitting_id] = eft
        keys[location_id, ship_id].add(fitting_id)
    fits = {}
    for fitting_id, eft in efts.items():
        carried: Counter = Counter()
        for item in parse_eft_items(eft):
            if item.stacked:
                carried[item.name] += item.quantity
        fits[fitting_id] = _Fit(fitted=fitted_modules(eft), carried=carried)
    names = {
        name for fit in fits.values() for name in fit.fitted + fit.carried
    }
    types = {
        eve_type.name: eve_type
        for eve_type in EveType.objects.filter(
            name__in=names, published=True
        ).select_related("eve_group")
    }
    # A name we don't know can't be looked for, so it is never missing.
    for fit in fits.values():
        for units in (fit.fitted, fit.carried):
            for name in [name for name in units if name not in types]:
                del units[name]
        for name in [n for n in fit.carried if not _is_used_up(types[n])]:
            del fit.carried[name]
    return {
        key: [fits[pk] for pk in sorted(ids)] for key, ids in keys.items()
    }, types


def _is_sibling(wanted: EveType, other: EveType) -> bool:
    """Whether ``other`` does the job of ``wanted``: another meta level or
    faction of it."""
    if not types_are_variants(wanted, other):
        return False
    group = wanted.eve_group
    if group.eve_category_id == MODULE_CATEGORY and not (
        group.name.startswith("Rig ")
    ):
        return True
    # These share words across kinds ("... Script", "Imperial Navy ... L"),
    # so one name has to be the other plus a faction or a variant.
    mine, others = family_words(wanted.name), family_words(other.name)
    return (mine <= others or others <= mine) and sorted(
        _SIZE_OR_NUMBER.findall(wanted.name)
    ) == sorted(_SIZE_OR_NUMBER.findall(other.name))


def _short(
    needed: Counter,
    aboard: dict[int, int],
    by_name: dict[str, EveType],
    by_id: dict[int, EveType],
) -> Counter:
    """What is needed and not aboard. Each unit aboard counts once: as
    itself first, then as a sibling of something still missing."""
    left = Counter(aboard)
    short: Counter = Counter()
    for name, units in needed.items():
        type_id = by_name[name].id
        used = min(units, left[type_id])
        left[type_id] -= used
        if units > used:
            short[name] = units - used
    for name in list(short):
        for type_id, spare in left.items():
            sibling = by_id.get(type_id)
            if spare <= 0 or sibling is None or not short[name]:
                continue
            if _is_sibling(by_name[name], sibling):
                used = min(short[name], spare)
                left[type_id] -= used
                short[name] -= used
    return +short


def _needs(
    fits: list[_Fit],
    aboard: dict[int, int],
    by_name: dict[str, EveType],
    by_id: dict[int, EveType],
) -> dict[str, int]:
    """What the ship needs to be the fit it is closest to, or nothing."""
    best, best_rank, best_short = None, (SAME_FIT, 0, -math.inf), Counter()
    for fit in fits:
        modules = fit.fitted.total()
        if not modules:
            continue
        missing = _short(fit.fitted, aboard, by_name, by_id).total()
        short = _short(fit.fitted + fit.carried, aboard, by_name, by_id)
        exact = sum(
            min(units, aboard.get(by_name[name].id, 0))
            for name, units in fit.fitted.items()
        )
        # Fits can differ by meta level or cargo alone, so those break ties.
        rank = (1 - missing / modules, exact, -short.total())
        if rank > best_rank:
            best, best_rank, best_short = fit, rank, short
    if best is None:
        return {}
    needs = {}
    for name, missing in best_short.items():
        # The fitted ones are filled first; spares may run down to half.
        if missing > best.carried[name] / 2:
            needs[name] = missing
    return needs


def ships_to_restock(user_ids: Optional[set[int]] = None) -> list[Restock]:
    """Every pilot's ships that are short of something, by deployment. Only
    at deployments the pilot may be told about."""
    fresh = EveCharacterSyncState.objects.filter(
        section=ASSETS, synced_at__gte=timezone.now() - STALE_AFTER
    )
    rows = DeployedShip.objects.filter(
        character__user__isnull=False,
        character_id__in=fresh.values("character_id"),
    )
    if user_ids is not None:
        rows = rows.filter(character__user_id__in=user_ids)
    ships = list(
        rows.order_by("character__character_name", "item_id").values_list(
            "character__user_id",
            "character__character_name",
            "location_id",
            "ship_id",
            "contents",
        )
    )
    if not ships:
        return []
    fits, by_name = _fits({row[2] for row in ships})
    by_id = EveType.objects.in_bulk(
        {row[3] for row in ships}
        | {int(type_id) for row in ships for type_id in row[4]}
    )

    found: dict[int, dict[int, dict[tuple, ShortShip]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for user_id, pilot, location_id, ship_id, contents in ships:
        needs = _needs(
            fits.get((location_id, ship_id), []),
            {int(type_id): units for type_id, units in contents.items()},
            by_name,
            by_id,
        )
        hull = by_id.get(ship_id)
        if not needs or hull is None:
            continue
        same = found[user_id][location_id]
        key = (pilot, ship_id, tuple(needs.items()))
        if key in same:
            same[key].count += 1
        else:
            same[key] = ShortShip(hull=hull.name, pilot=pilot, needs=needs)

    restocks = []
    for user in User.objects.filter(pk__in=list(found)).order_by("pk"):
        # Hidden deployments aren't in here, nor ones that have ended.
        with feature_batch(user):
            deployments = stagings_for(user).deployments
        for row in deployments:
            short = found[user.pk].get(row["location_id"])
            place = place_name(row["short_name"] or row["name"])
            if short and place:
                restocks.append(
                    Restock(
                        user_id=user.pk,
                        location_id=row["location_id"],
                        campaign_id=row["campaign_id"],
                        place=place,
                        ships=list(short.values()),
                    )
                )
    return restocks
