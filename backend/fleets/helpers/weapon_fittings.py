"""
The fittings catalog's weapons, for the desktop FC Weapon Timer.

The timer shows a fit's weapon and how far each ammo it carries reaches. A
fleet's own fits come from GET /{fleet_id}/window/weapons
(fleet_window.fleet_weapons); these two reads let the FC pick any other
catalog fitting, for a fleet without a doctrine or a ship that is not in it.

- The index names every catalog fitting that has a weapon. It only parses
  the fits and is cached until a fitting or the static data changes.
- One fitting's weapon is the full reach maths (a dogma pass per ammo), so
  it is worked out when the FC picks that fitting and cached per fitting.
"""

from django.db.models import Count, Max

from app.cache import cache_get, cache_set
from eveuniverse.models import EveType
from fittings.models import EveFitting

INDEX_KEY = "fleets:window:weapon_fittings:v1"
INDEX_CACHE_SECONDS = 3600
WEAPON_CACHE_SECONDS = 86400


def _iso(value):
    return value.isoformat() if value else None


def _weapon_key(fitting_id: int) -> str:
    return f"fleets:window:weapon_fitting:v2:{fitting_id}"


def _hulls(ship_ids) -> dict[int, tuple[str, str]]:
    """Hull type id -> (ship name, hull class), from the universe cache."""
    return {
        type_id: (name, group_name or "")
        for type_id, name, group_name in EveType.objects.filter(
            id__in=set(ship_ids)
        ).values_list("id", "name", "eve_group__name")
    }


def _ship_name(fitting, hulls) -> str:
    name = hulls.get(fitting.ship_id, ("", ""))[0]
    return name or EveFitting.ship_name_from_eft(fitting.eft_format or "")


def _build_index(sde) -> list[dict]:
    # pylint: disable=import-outside-toplevel
    from capabilities.engine.fit import parse_fit
    from capabilities.engine.weapon import pick_primary_weapon

    fittings = list(
        EveFitting.objects.exclude(eft_format="").only(
            "id", "name", "ship_id", "eft_format"
        )
    )
    hulls = _hulls(f.ship_id for f in fittings)
    rows = []
    for fitting in fittings:
        fit = parse_fit(sde, fitting.eft_format)
        picked = pick_primary_weapon(sde, fit) if fit.hull else None
        if not picked:
            continue
        rows.append(
            {
                "key": f"f:{fitting.id}",
                "fitting_id": fitting.id,
                "name": fitting.name,
                "ship_type_id": fitting.ship_id,
                "ship_name": _ship_name(fitting, hulls),
                "ship_group": hulls.get(fitting.ship_id, ("", ""))[1],
                "weapon_type_id": picked[0],
                "weapon_name": sde.name(picked[0]),
            }
        )
    rows.sort(key=lambda r: (r["ship_group"], r["name"].lower(), r["key"]))
    return rows


def weapon_fittings() -> list[dict]:
    """Every catalog fitting with a weapon, by hull class then name."""
    # pylint: disable=import-outside-toplevel
    from capabilities.services import current_sde, current_sde_build

    # The stamp needs only the build number: a cached index is checked
    # without loading the static data, which is loaded only on a miss.
    build = current_sde_build()
    if build is None:
        return []
    totals = EveFitting.objects.aggregate(
        count=Count("id"), changed=Max("updated_at")
    )
    stamp = [build, totals["count"], _iso(totals["changed"])]
    cached = cache_get(INDEX_KEY)
    if cached is not None and cached["stamp"] == stamp:
        return cached["data"]
    sde = current_sde()
    if sde is None:
        return []
    data = _build_index(sde)
    cache_set(INDEX_KEY, {"stamp": stamp, "data": data}, INDEX_CACHE_SECONDS)
    return data


def weapon_fitting(fitting_id: int) -> dict | None:
    """One catalog fitting's weapon and ammo, as a fleet window weapon.

    None when there is no such fitting, it has no weapon, or the static
    data is not loaded. `role` is empty: a catalog fitting has a doctrine
    role only inside a doctrine.
    """
    # pylint: disable=import-outside-toplevel
    from capabilities.engine.weapon import extract_primary_weapon
    from capabilities.services import current_sde, current_sde_build

    fitting = (
        EveFitting.objects.filter(id=fitting_id)
        .only("id", "name", "ship_id", "eft_format", "updated_at")
        .first()
    )
    build = current_sde_build() if fitting else None
    if build is None:
        return None
    # Checked against the build number alone; the static data is loaded
    # only when the weapon has to be worked out.
    stamp = [build, _iso(fitting.updated_at)]
    cached = cache_get(_weapon_key(fitting.id))
    if cached is not None and cached["stamp"] == stamp:
        return cached["data"]
    sde = current_sde()
    if sde is None:
        return None
    weapon = extract_primary_weapon(sde, fitting.eft_format or "")
    data = None
    if weapon:
        data = {
            "key": f"f:{fitting.id}",
            "ship_name": _ship_name(fitting, _hulls([fitting.ship_id])),
            "ship_type_id": fitting.ship_id,
            "role": "",
            **weapon,
        }
    cache_set(
        _weapon_key(fitting.id),
        {"stamp": stamp, "data": data},
        WEAPON_CACHE_SECONDS,
    )
    return data
