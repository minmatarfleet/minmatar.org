"""Validation of doctrine inputs shared by admin edits and proposals."""

from fittings.helpers.fitting_specs import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    SpecError,
)
from fittings.capital_order import (
    CapitalClass,
    CapitalOrder,
    capital_classes,
)
from fittings.fleet_role import FleetRole
from fittings.variant import DoctrineVariant
from fittings.models import (
    DOCTRINE_FITTING_ROLES,
    ChangeRequestStatus,
    EveDoctrine,
    EveFitting,
)


def clean_composition(composition) -> dict:
    """{role: sorted unique live fitting ids}; unknown fittings rejected."""
    result = {
        role: sorted(set(getattr(composition, role)))
        for role in DOCTRINE_FITTING_ROLES
    }
    check_fittings_exist(result)
    return result


def _clean_choices(chosen: dict, known, listed: set, unknown: str) -> dict:
    result = {}
    for fitting_id, choice in sorted(
        (int(key), value) for key, value in chosen.items()
    ):
        if choice and choice not in known.values:
            raise SpecError(unknown)
        if choice and fitting_id in listed:
            result[str(fitting_id)] = str(choice)
    return result


def clean_fleet_roles(fleet_roles: dict, composition: dict) -> dict:
    """``{fitting id: role}`` for the fits still in the composition. A blank
    role is no choice: the fit's modules decide."""
    listed = {i for role_ids in composition.values() for i in role_ids}
    return _clean_choices(
        fleet_roles, FleetRole, listed, "Unknown fleet role."
    )


def clean_capital_order(capital_order: dict, composition: dict) -> dict:
    """``{fitting id: place}`` for the fits still among the capitals. Each
    class has one primary at most."""
    result = _clean_choices(
        capital_order,
        CapitalOrder,
        set(composition["capitals"]),
        "Unknown capital order.",
    )
    primaries = EveFitting.objects.filter(
        pk__in=[i for i, place in result.items() if place == "primary"]
    ).values_list("ship_id", flat=True)
    classes = capital_classes(primaries)
    taken = [classes[ship_id] for ship_id in primaries if ship_id in classes]
    for capital_class in CapitalClass:
        if taken.count(capital_class) > 1:
            raise SpecError(f"{capital_class.label}: only one can be primary.")
    return result


def clean_navy_ships(body) -> dict:
    """The Navy list a create or edit body names, if any."""
    if body.navy_composition is None:
        return {}
    composition = clean_composition(body.navy_composition)
    payload = {"navy_composition": composition}
    if body.navy_fleet_roles is not None:
        payload["navy_fleet_roles"] = clean_fleet_roles(
            body.navy_fleet_roles, composition
        )
    return payload


def clean_default_variants(default_variants: dict, location_ids) -> dict:
    """``{location id: variant}`` for the places the doctrine is flown from."""
    return _clean_choices(
        default_variants,
        DoctrineVariant,
        set(location_ids),
        "Unknown variant.",
    )


def check_fittings_exist(composition: dict) -> None:
    ids = {i for role_ids in composition.values() for i in role_ids}
    if EveFitting.objects.filter(pk__in=ids).count() != len(ids):
        raise SpecError("Unknown fitting in the composition.")


def check_name_and_type(
    name: str, doctrine_type: str, description: str, exclude_pk=None
) -> None:
    if not name:
        raise SpecError("Name is required.")
    if len(name) > MAX_NAME_LENGTH:
        raise SpecError("The doctrine name is too long.")
    if doctrine_type not in dict(EveDoctrine.type_choices):
        raise SpecError("Unknown doctrine type.")
    if len(description or "") > MAX_DESCRIPTION_LENGTH:
        raise SpecError("Description is too long.")
    taken = EveDoctrine.objects.filter(name=name)
    if exclude_pk:
        taken = taken.exclude(pk=exclude_pk)
    if taken.exists():
        raise SpecError("A doctrine with that name already exists.")


def validate_doctrine_values(
    body, *, retired: bool, location_ids, exclude_pk=None
) -> dict:
    """The full doctrine payload for a create or edit body."""
    name = body.name.strip()
    check_name_and_type(name, body.type, body.description, exclude_pk)
    composition = clean_composition(body.composition)
    payload = {
        "name": name,
        "type": body.type,
        "description": body.description,
        "retired": retired,
        "composition": composition,
        "location_ids": sorted(location_ids),
    }
    # None: the caller doesn't know about roles, so they stay as they are.
    if body.fleet_roles is not None:
        payload["fleet_roles"] = clean_fleet_roles(
            body.fleet_roles, composition
        )
    if body.capital_order is not None:
        payload["capital_order"] = clean_capital_order(
            body.capital_order, composition
        )
    if body.navy_variant is not None:
        payload["navy_variant"] = body.navy_variant
    payload.update(clean_navy_ships(body))
    if body.default_variants is not None:
        payload["default_variants"] = clean_default_variants(
            body.default_variants, location_ids
        )
    return payload


def never_approved(doctrine: EveDoctrine) -> bool:
    """A soft-deleted row from a proposal that never went live."""
    requests = doctrine.change_requests.filter(change_kind="doctrine_create")
    return (
        requests.exists()
        and not requests.filter(status=ChangeRequestStatus.APPROVED).exists()
    )
