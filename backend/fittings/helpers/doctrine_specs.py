"""Validation of doctrine inputs shared by admin edits and proposals."""

from fittings.helpers.fitting_specs import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    SpecError,
)
from fittings.fleet_role import FleetRole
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


def clean_fleet_roles(fleet_roles: dict, composition: dict) -> dict:
    """``{fitting id: role}`` for the fits still in the composition. A blank
    role is no choice: the fit's modules decide."""
    listed = {i for role_ids in composition.values() for i in role_ids}
    result = {}
    for fitting_id, role in sorted(
        (int(key), value) for key, value in fleet_roles.items()
    ):
        if role and role not in FleetRole.values:
            raise SpecError("Unknown fleet role.")
        if role and fitting_id in listed:
            result[str(fitting_id)] = str(role)
    return result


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
    return payload


def never_approved(doctrine: EveDoctrine) -> bool:
    """A soft-deleted row from a proposal that never went live."""
    requests = doctrine.change_requests.filter(change_kind="doctrine_create")
    return (
        requests.exists()
        and not requests.filter(status=ChangeRequestStatus.APPROVED).exists()
    )
