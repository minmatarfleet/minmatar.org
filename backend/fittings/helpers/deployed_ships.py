"""What is inside a pilot's doctrine ships at a deployment.

The asset sync already reads everything inside a ship; this keeps it for the
doctrine hulls at a deployment, for ``fittings.helpers.restock``."""

from __future__ import annotations

from collections import Counter, defaultdict

from eveonline.helpers.db_sync import replace_with_bulk_create
from eveonline.models import EveCharacter, EveLocation
from fittings.models import DeployedShip, EveDoctrineFitting

# Hold whole ships: what is in those isn't the carrying ship's.
SHIP_BAYS = frozenset({"ShipHangar", "FrigateEscapeBay"})


def _hulls_by_location() -> dict[int, set[int]]:
    """{deployment: the hulls of the doctrines flown from it}"""
    hulls: dict[int, set[int]] = defaultdict(set)
    for location_id, ship_id in EveDoctrineFitting.objects.filter(
        doctrine__locations__in=EveLocation.objects.filter(
            deployment_active=True
        ),
        doctrine__deleted__isnull=True,
        fitting__deleted__isnull=True,
    ).values_list("doctrine__locations__location_id", "fitting__ship_id"):
        hulls[location_id].add(ship_id)
    return hulls


def _aboard(ship_item_id: int, inside: dict[int, list[dict]]) -> Counter:
    """Units of each type in the ship, containers in its hold included."""
    totals: Counter = Counter()
    seen = {ship_item_id}
    queue = [ship_item_id]
    while queue:
        for asset in inside.get(queue.pop(), ()):
            if asset["location_flag"] in SHIP_BAYS or asset["item_id"] in seen:
                continue
            seen.add(asset["item_id"])
            queue.append(asset["item_id"])
            totals[asset["type_id"]] += asset["quantity"]
    return totals


def store_deployed_ships(character: EveCharacter, assets: list[dict]) -> int:
    """Keeps what is inside the character's assembled doctrine ships at a
    deployment. Writes only when something changed. Returns the ships."""
    hulls = _hulls_by_location()
    inside: dict[int, list[dict]] = defaultdict(list)
    if hulls:
        for asset in assets:
            inside[asset["location_id"]].append(asset)
    new = {
        asset["item_id"]: (
            asset["type_id"],
            location_id,
            {
                str(type_id): units
                for type_id, units in _aboard(asset["item_id"], inside).items()
            },
        )
        for location_id, ship_ids in hulls.items()
        for asset in inside.get(location_id, ())
        # A packaged ship isn't a singleton, and has nothing inside.
        if asset["is_singleton"] and asset["type_id"] in ship_ids
    }
    rows = DeployedShip.objects.filter(character=character)
    old = {
        item_id: (ship_id, location_id, contents)
        for item_id, ship_id, location_id, contents in rows.values_list(
            "item_id", "ship_id", "location_id", "contents"
        )
    }
    if new != old:
        replace_with_bulk_create(
            delete_queryset=rows,
            instances=[
                DeployedShip(
                    character=character,
                    item_id=item_id,
                    ship_id=ship_id,
                    location_id=location_id,
                    contents=contents,
                )
                for item_id, (ship_id, location_id, contents) in new.items()
            ],
        )
    return len(new)
