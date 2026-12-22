"""Does a proposed fit go together? The fitting engine's answer at all V."""

from capabilities.engine.dogma import check_fit
from capabilities.engine.fit import parse_fit
from capabilities.engine.sde import CAT_SKILL
from capabilities.engine.slots import slot_problems
from capabilities.services import current_sde
from fittings.eft import parse_eft_items
from fittings.models import EveFitting

# More than any hull holds: a text this long is no fit, and slow to check.
MAX_MODULES = 50


def check_eft(
    eft: str, pod: str = "", substitutes: dict[int, int] | None = None
) -> dict | None:
    """Slots, hardpoints, CPU, power grid, calibration and drones with every
    skill at V.

    None when the engine can't check it: no static data loaded yet, a hull,
    module or charge it doesn't know (Upwell structures), or far too many
    modules. Cargo it doesn't know (a Mobile Depot, Liquid Ozone) takes no
    slot, CPU or power grid, so it doesn't stop the check.
    """
    sde = current_sde()
    if sde is None:
        return None
    fit = parse_fit(sde, eft, pod)
    fitted = {
        name
        for item in parse_eft_items(eft)
        if not item.stacked
        for name in (item.name, item.charge)
    }
    if (
        fit.hull is None
        or not fitted.isdisjoint(fit.unknown)
        or len(fit.modules) > MAX_MODULES
    ):
        return None
    skills = {
        type_id: 5
        for type_id in sde.types
        if sde.category(type_id) == CAT_SKILL
    }
    items = fit.fit_items(substitutes)
    result = check_fit(sde, items, skills)
    no_place = slot_problems(sde, fit.hull, [m[0] for m in items.modules])
    return {
        "fits": result.fits and not no_place,
        "problems": no_place + list(result.problems),
        **{
            field: round(getattr(result, field), 2)
            for field in (
                "cpu_used",
                "cpu_output",
                "power_used",
                "power_output",
                "calibration_used",
                "calibration_output",
            )
        },
    }


def check_change_request(kind: str, change_request) -> dict | None:
    """The check of the fit a request proposes, or None without one."""
    if kind != "fitting":
        return None
    payload = change_request.payload
    fitting = EveFitting.all_objects.get(pk=change_request.fitting_id)
    if change_request.change_kind == "substitution_add":
        return check_eft(
            fitting.eft_format,
            fitting.minimum_pod or "",
            {payload["preferred_module_id"]: payload["substitute_module_id"]},
        )
    if change_request.change_kind not in (
        "fitting_create",
        "fitting_versioned",
        "refit_create",
        "refit_update",
    ):
        return None
    pod = payload.get("minimum_pod", fitting.minimum_pod) or ""
    return check_eft(payload["eft_format"], pod)
