"""Compare the fit a pilot died in with the fits their fleet asked for.

It informs the pilot and the SRP team; it never decides a claim.
"""

from collections import Counter

from eveuniverse.models import EveType

from fittings.eft import fitted_modules
from fittings.models import EveFittingRefit
from fleets.models import EveFleetFittingRefit
from fleets.helpers.composition import fleet_composition

# Killmail item flags of fitted slots: low, mid, high, rig, subsystem.
FITTED_FLAGS = frozenset([*range(11, 35), *range(92, 100), *range(125, 133)])
CHARGE_CATEGORY = 8

MATCH = "match"
DIFFERENT = "different"
# The fleet has fits, but none for this hull.
NOT_LISTED = "not_listed"


def killmail_modules(items: list[dict]) -> Counter:
    """Fitted module names on a killmail, without the ammo loaded in them."""
    fitted = [item for item in items or [] if item.get("flag") in FITTED_FLAGS]
    types = {
        type_id: (name, category)
        for type_id, name, category in EveType.objects.filter(
            id__in={item["item_type_id"] for item in fitted}
        ).values_list("id", "name", "eve_group__eve_category_id")
    }
    # One module per slot: a charge shares its module's flag, and shows twice
    # when part of the stack dropped.
    slots: dict[int, str] = {}
    for item in fitted:
        name, category = types.get(item["item_type_id"], (None, None))
        if name and category != CHARGE_CATEGORY:
            slots[item["flag"]] = name
    return Counter(slots.values())


def _fleet_fits(fleet) -> dict[int, list[tuple[str, Counter]]]:
    """Every accepted fit per hull: the composition's and their refits."""
    entries = fleet_composition(fleet)
    refits: dict[str, list[str]] = {}
    for fitting_id, eft in EveFittingRefit.objects.filter(
        base_fitting_id__in=[e.fitting_id for e in entries if e.fitting_id]
    ).values_list("base_fitting_id", "eft_format"):
        refits.setdefault(f"f:{fitting_id}", []).append(eft)
    for (
        fitting_id,
        fleet_fitting_id,
        eft,
    ) in EveFleetFittingRefit.objects.filter(eve_fleet=fleet).values_list(
        "fitting_id", "fleet_fitting_id", "eft_format"
    ):
        key = f"f:{fitting_id}" if fitting_id else f"m:{fleet_fitting_id}"
        refits.setdefault(key, []).append(eft)

    fits: dict[int, list[tuple[str, Counter]]] = {}
    for entry in entries:
        for eft in [entry.eft_format, *refits.get(entry.key, [])]:
            modules = fitted_modules(eft or "")
            if modules:
                fits.setdefault(entry.ship_id, []).append(
                    (entry.name, modules)
                )
    return fits


def _rows(modules: Counter, type_ids: dict[str, int]) -> list[dict]:
    return [
        {"type_id": type_ids.get(name), "name": name, "quantity": quantity}
        for name, quantity in sorted(modules.items())
    ]


def check_fit(fleet, ship_type_id: int, items: list[dict]) -> dict | None:
    """How the lost fit differs from the closest fit the fleet asked for.

    None when there is nothing to compare: no fleet, or a fleet without fits.
    """
    fits = _fleet_fits(fleet) if fleet else {}
    if not fits:
        return None
    if ship_type_id not in fits:
        return {
            "status": NOT_LISTED,
            "fit_name": "",
            "missing": [],
            "extra": [],
        }

    flown = killmail_modules(items)
    name, asked = min(
        fits[ship_type_id],
        key=lambda fit: ((fit[1] - flown).total() + (flown - fit[1]).total()),
    )
    missing, extra = asked - flown, flown - asked
    type_ids = dict(
        EveType.objects.filter(name__in={*missing, *extra}).values_list(
            "name", "id"
        )
    )
    return {
        "status": DIFFERENT if missing or extra else MATCH,
        "fit_name": name,
        "missing": _rows(missing, type_ids),
        "extra": _rows(extra, type_ids),
    }
