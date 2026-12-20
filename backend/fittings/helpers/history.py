"""Change history of a fitting or doctrine and restoring an earlier version
(RDY-06).

A restore applies the old values as a NEW change, so history keeps growing
and nothing is overwritten. Fitting admins apply it directly; everyone else
with the propose feature files it as a change request.
"""

from django.db import transaction

from audit.helpers import record_change
from fittings.eft import parse_eft_header
from fittings.helpers.change_request_api import (
    doctrine_diffs,
    fitting_diffs,
)
from fittings.helpers.doctrine_changes import (
    apply_doctrine_payload,
    doctrine_state_changed,
)
from fittings.helpers.doctrine_specs import check_name_and_type
from fittings.helpers.fitting_changes import (
    apply_fitting_payload,
    build_fitting_payload_from_instance,
    fitting_payload_changed,
    submit_fitting_change_request,
)
from fittings.helpers.fitting_specs import SpecError
from fittings.helpers.proposals import (
    ProposalConflict,
    doctrine_payload_from_instance,
    submit_doctrine_request,
)
from fittings.models import (
    DOCTRINE_FITTING_ROLES,
    EveDoctrine,
    EveDoctrineHistory,
    EveFitting,
    EveFittingHistory,
)


def fitting_payload_from_history(
    fitting: EveFitting, row: EveFittingHistory
) -> dict:
    payload = build_fitting_payload_from_instance(fitting)
    payload.update(
        {
            "eft_format": row.eft_format,
            "description": row.description,
            "aliases": row.aliases,
            "minimum_pod": row.minimum_pod,
            "recommended_pod": row.recommended_pod,
            "tags": sorted(row.tags or []),
        }
    )
    return payload


def doctrine_payload_from_history(
    doctrine: EveDoctrine, row: EveDoctrineHistory
) -> dict:
    """Old values; fittings that are gone since are dropped from roles."""
    live = set(EveFitting.objects.values_list("pk", flat=True))
    composition = {
        role: sorted(
            i for i in (row.composition or {}).get(role, []) if i in live
        )
        for role in DOCTRINE_FITTING_ROLES
    }
    payload = doctrine_payload_from_instance(doctrine)
    payload.update(
        {
            "name": row.name,
            "type": row.type,
            "description": row.description,
            "composition": composition,
        }
    )
    return payload


def fitting_history(fitting: EveFitting) -> list[dict]:
    versions = []
    for row in fitting.version_history.all()[:100]:
        payload = fitting_payload_from_history(fitting, row)
        versions.append(
            {
                "id": row.pk,
                "version_id": row.superseded_version_id,
                "created_at": row.created_at.isoformat(),
                "name": row.name,
                "diffs": fitting_diffs(fitting, payload),
            }
        )
    return versions


def doctrine_history(doctrine: EveDoctrine) -> list[dict]:
    versions = []
    for row in doctrine.version_history.all()[:100]:
        payload = doctrine_payload_from_history(doctrine, row)
        versions.append(
            {
                "id": row.pk,
                "version_id": row.superseded_version_id,
                "created_at": row.created_at.isoformat(),
                "name": row.name,
                "diffs": doctrine_diffs(doctrine, payload),
            }
        )
    return versions


def restore_fitting(user, fitting: EveFitting, row, *, admin: bool, note=""):
    """Returns (diffs, applied, change request or None)."""
    payload = fitting_payload_from_history(fitting, row)
    if not fitting_payload_changed(fitting, payload):
        raise SpecError("Nothing changed.")
    derived = parse_eft_header(payload["eft_format"])[1]
    clash = EveFitting.objects.filter(name=derived).exclude(pk=fitting.pk)
    if derived and clash.exists():
        raise SpecError(f"A fitting named {derived!r} already exists.")
    diffs = fitting_diffs(fitting, payload)
    if not admin:
        try:
            request = submit_fitting_change_request(
                fitting,
                change_kind="fitting_versioned",
                payload=payload,
                user=user,
                note=note
                or f"Restore of version from {row.created_at:%Y-%m-%d}",
            )
        except ValueError as exc:
            raise ProposalConflict(str(exc)) from exc
        return diffs, False, request
    with transaction.atomic():
        eft_changed = payload["eft_format"] != (fitting.eft_format or "")
        apply_fitting_payload(fitting, payload)
        if eft_changed:
            fitting.refits.update(needs_review=True)
        record_change(
            user,
            f"Restored fitting {fitting.name} (#{fitting.pk}) to the "
            f"version of {row.created_at:%Y-%m-%d %H:%M}",
        )
    return diffs, True, None


def restore_doctrine(
    user, doctrine: EveDoctrine, row, *, admin: bool, note=""
):
    """Returns (diffs, applied, change request or None)."""
    payload = doctrine_payload_from_history(doctrine, row)
    if not doctrine_state_changed(doctrine, payload):
        raise SpecError("Nothing changed.")
    check_name_and_type(
        payload["name"],
        payload["type"],
        payload["description"],
        exclude_pk=doctrine.pk if not doctrine.retired else None,
    )
    diffs = doctrine_diffs(doctrine, payload)
    if not admin:
        request = submit_doctrine_request(
            user,
            doctrine,
            payload,
            "full",
            note or f"Restore of version from {row.created_at:%Y-%m-%d}",
        )
        return diffs, False, request
    with transaction.atomic():
        apply_doctrine_payload(doctrine, payload)
        record_change(
            user,
            f"Restored doctrine {doctrine.name} (#{doctrine.pk}) to the "
            f"version of {row.created_at:%Y-%m-%d %H:%M}",
        )
    return diffs, True, None
