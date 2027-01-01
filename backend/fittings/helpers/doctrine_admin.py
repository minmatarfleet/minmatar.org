"""Direct (no review) doctrine changes for fitting admins (RDY-02, 03).

Each writes an audit entry. Content changes use ``apply_doctrine_payload``
so they are versioned in the doctrine's history like an approved request.
"""

from django.db import transaction

from audit.helpers import record_change
from fittings.helpers.doctrine_changes import (
    apply_doctrine_payload,
    doctrine_state_changed,
)
from fittings.helpers.doctrine_specs import (
    check_name_and_type,
    never_approved,
    validate_doctrine_values,
)
from fittings.helpers.fitting_specs import SpecError
from fittings.helpers.proposals import doctrine_payload_from_instance
from fittings.models import (
    EveDoctrine,
    EveDoctrineFitting,
)
from fittings.revisions import changes_directly


@changes_directly
@transaction.atomic
def admin_create_doctrine(user, body) -> EveDoctrine:
    payload = validate_doctrine_values(body, retired=False, location_ids=[])
    doctrine = EveDoctrine.objects.create(
        name=payload["name"],
        type=payload["type"],
        description=payload["description"],
        navy_variant=payload.get("navy_variant", False),
    )
    for role, fitting_ids in payload["composition"].items():
        for fitting_id in fitting_ids:
            EveDoctrineFitting.objects.create(
                doctrine=doctrine,
                fitting_id=fitting_id,
                role=role,
                fleet_role=payload.get("fleet_roles", {}).get(
                    str(fitting_id), ""
                ),
                capital_order=(
                    payload.get("capital_order", {}).get(str(fitting_id), "")
                    if role == "capitals"
                    else ""
                ),
            )
    record_change(
        user,
        f"Created doctrine {doctrine.name} (#{doctrine.pk})",
        screen="doctrines",
    )
    return doctrine


@changes_directly
@transaction.atomic
def admin_update_doctrine(user, doctrine: EveDoctrine, body) -> EveDoctrine:
    current = doctrine_payload_from_instance(doctrine)
    payload = validate_doctrine_values(
        body,
        retired=doctrine.retired,
        location_ids=current["location_ids"],
        exclude_pk=doctrine.pk,
    )
    if "default_variants" in payload:
        # Kept where the admin named none, as for a proposal.
        payload["default_variants"] = {
            **current["default_variants"],
            **payload["default_variants"],
        }
    if not doctrine_state_changed(doctrine, payload):
        raise SpecError("Nothing changed.")
    apply_doctrine_payload(doctrine, payload)
    record_change(
        user,
        f"Edited doctrine {payload['name']} (#{doctrine.pk})",
        screen="doctrines",
    )
    return EveDoctrine.all_objects.get(pk=doctrine.pk)


@changes_directly
@transaction.atomic
def admin_set_protection(user, doctrine: EveDoctrine, doctrine_type: str):
    """Set the doctrine's protection level (its ``type``)."""
    check_name_and_type(
        doctrine.name,
        doctrine_type,
        doctrine.description,
        exclude_pk=doctrine.pk,
    )
    if doctrine_type == doctrine.type:
        raise SpecError("Nothing changed.")
    payload = doctrine_payload_from_instance(doctrine)
    old_type = doctrine.type
    payload["type"] = doctrine_type
    apply_doctrine_payload(doctrine, payload)
    record_change(
        user,
        f"Set protection of doctrine {doctrine.name} (#{doctrine.pk}) "
        f"from {old_type} to {doctrine_type}",
        screen="doctrines",
    )
    return EveDoctrine.all_objects.get(pk=doctrine.pk)


@changes_directly
@transaction.atomic
def admin_retire_doctrine(user, doctrine: EveDoctrine) -> EveDoctrine:
    if doctrine.retired:
        raise SpecError("Already retired.")
    payload = doctrine_payload_from_instance(doctrine)
    payload["retired"] = True
    apply_doctrine_payload(doctrine, payload)
    record_change(
        user,
        f"Retired doctrine {doctrine.name} (#{doctrine.pk})",
        screen="doctrines",
    )
    return EveDoctrine.all_objects.get(pk=doctrine.pk)


@changes_directly
@transaction.atomic
def admin_restore_doctrine(user, doctrine: EveDoctrine) -> EveDoctrine:
    if not doctrine.retired:
        raise SpecError("Not retired.")
    if never_approved(doctrine):
        raise SpecError("That doctrine was never approved.")
    check_name_and_type(
        doctrine.name, doctrine.type, doctrine.description, doctrine.pk
    )
    payload = doctrine_payload_from_instance(doctrine)
    payload["retired"] = False
    apply_doctrine_payload(doctrine, payload)
    record_change(
        user,
        f"Restored doctrine {doctrine.name} (#{doctrine.pk})",
        screen="doctrines",
    )
    return EveDoctrine.all_objects.get(pk=doctrine.pk)
