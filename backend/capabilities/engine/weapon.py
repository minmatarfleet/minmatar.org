"""The main weapon of a doctrine fit and how far each ammo it carries reaches.

Read by the desktop FC Weapon Timer, through fleets.helpers.fleet_window
(the fleet's doctrine and own fits) and fleets.helpers.weapon_fittings
(the fittings catalog). Numbers are for one ship with every skill at V, no
implants, boosts or heat, and only passive and online effects (a tracking
computer's range bonus is not counted).
"""

from __future__ import annotations

from collections import Counter, OrderedDict

from capabilities.engine.dogma import Dogma
from capabilities.engine.fit import ParsedFit, can_load, parse_fit
from capabilities.engine.sde import CAT_SKILL, SdeData

ATTR_CYCLE_MS = 51  # speed
ATTR_RELOAD_MS = 1795  # reloadTime
ATTR_OPTIMAL_M = 54  # maxRange
ATTR_FALLOFF_M = 158
ATTR_MISSILE_VELOCITY = 37  # maxVelocity, m/s
ATTR_MISSILE_FLIGHT_MS = 281  # explosionDelay
# Payload name -> charge damage attribute.
DAMAGE_ATTRS = {
    "em": 114,
    "thermal": 118,
    "kinetic": 117,
    "explosive": 116,
}

_CACHE_SIZE = 64


def _base_damage(sde: SdeData, charge: int) -> float:
    attrs = sde.attrs(charge)
    return sum(attrs.get(a) or 0.0 for a in DAMAGE_ATTRS.values())


def _all_v(sde: SdeData) -> dict[int, int]:
    return {
        s: 5
        for s, (_, g) in sde.types.items()
        if sde.groups.get(g, ["", 0])[1] == CAT_SKILL
    }


def pick_primary_weapon(
    sde: SdeData, fit: ParsedFit
) -> tuple[int, int, list[int]] | None:
    """(weapon type, how many fitted, the damaging charges it can load).

    Only an online module with ammo that does damage counts, which leaves
    out cap boosters, scripts, command bursts and repair paste. The most fitted
    wins; a tie goes to the one listed first.
    """
    # An offline gun doesn't fire, so it neither counts nor is picked.
    online_ids = [t for t, online, _ in fit.modules if online]
    counts = Counter(online_ids)
    best, most = None, 0
    for module in dict.fromkeys(online_ids):
        charges = [
            c
            # A charge loaded in six guns is listed six times.
            for c in dict.fromkeys(fit.charges)
            if can_load(sde, module, c) and _base_damage(sde, c) > 0
        ]
        if charges and counts[module] > most:
            most = counts[module]
            best = (module, most, charges)
    return best


def _damage_types(damage: dict[str, float]) -> list[str]:
    """The one or two damage types the ammo does most of, largest first."""
    dealt = [name for name, value in damage.items() if value > 0]
    return sorted(dealt, key=lambda name: -damage[name])[:2]


def _charge_row(
    sde: SdeData, fit: ParsedFit, skills, weapon: int, charge: int
) -> tuple[dict, float, float]:
    items = fit.fit_items()
    items.modules = [
        (t, online, charge if t == weapon else c)
        for t, online, c in items.modules
    ]
    dogma = Dogma(sde, items, skills)
    module = next(m for m in dogma.modules if m.type_id == weapon and m.online)
    damage = {
        name: dogma.value(module.child, attr)
        for name, attr in DAMAGE_ATTRS.items()
    }
    cycle_s = dogma.value(module, ATTR_CYCLE_MS) / 1000.0
    reload_s = dogma.value(module, ATTR_RELOAD_MS) / 1000.0
    if ATTR_MISSILE_FLIGHT_MS in sde.attrs(charge):
        # A missile: how far it flies. It has no falloff.
        optimal_m = (
            dogma.value(module.child, ATTR_MISSILE_VELOCITY)
            * dogma.value(module.child, ATTR_MISSILE_FLIGHT_MS)
            / 1000.0
        )
        falloff_m = 0.0
    else:
        optimal_m = dogma.value(module, ATTR_OPTIMAL_M)
        falloff_m = dogma.value(module, ATTR_FALLOFF_M)
    row = {
        "type_id": charge,
        "name": sde.name(charge),
        "optimal_km": round(optimal_m / 1000.0, 1),
        "falloff_km": round(falloff_m / 1000.0, 1),
        "damage_types": _damage_types(damage),
    }
    return row, cycle_s, reload_s


def extract_primary_weapon(sde: SdeData, eft: str) -> dict | None:
    """The fit's main weapon and its ammo, or None when it has none.

    damage_types are the one or two types the ammo does most of, largest
    first. For a missile, optimal_km is its flight range and falloff_km
    is 0. count is how many of the weapon are fitted online.
    """
    # Kept on the snapshot, so a new static data build starts empty.
    cache = sde.__dict__.setdefault("_weapon_cache", OrderedDict())
    key = eft or ""
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    fit = parse_fit(sde, eft or "")
    picked = pick_primary_weapon(sde, fit) if fit.hull else None
    weapon = None
    if picked:
        module, count, charges = picked
        skills = _all_v(sde)
        rows = [_charge_row(sde, fit, skills, module, c) for c in charges]
        weapon = {
            "type_id": module,
            "name": sde.name(module),
            # Online copies of the weapon: how many guns the FC's rack shows.
            "count": count,
            "cycle_s": round(rows[0][1], 2),
            "reload_s": round(rows[0][2], 1),
            "charges": [row for row, _, _ in rows],
        }
    # Least recently used goes first, so an FC browsing the catalog keeps
    # the fleet's own fits warm.
    cache[key] = weapon
    if len(cache) > _CACHE_SIZE:
        cache.popitem(last=False)
    return weapon
