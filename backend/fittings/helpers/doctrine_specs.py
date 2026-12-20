"""Validation of doctrine inputs shared by admin edits and proposals."""

from fittings.helpers.fitting_specs import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    SpecError,
)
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
    return {
        "name": name,
        "type": body.type,
        "description": body.description,
        "retired": retired,
        "composition": clean_composition(body.composition),
        "location_ids": sorted(location_ids),
    }


def never_approved(doctrine: EveDoctrine) -> bool:
    """A soft-deleted row from a proposal that never went live."""
    requests = doctrine.change_requests.filter(change_kind="doctrine_create")
    return (
        requests.exists()
        and not requests.filter(status=ChangeRequestStatus.APPROVED).exists()
    )
