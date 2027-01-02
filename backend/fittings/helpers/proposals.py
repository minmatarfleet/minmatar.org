"""Proposals from readiness members (RDY-22, 23, 24, 30).

A proposal is a change request. Creating a fitting or doctrine stores a
soft-deleted placeholder row (the way the admin already queues a new
fitting) that approval brings live, so a proposal never shows on the site
before a reviewer approves it. Reviewing, tiers and approvals are the
existing ones in ``fitting_changes`` / ``doctrine_changes``.
"""

from django.db import transaction

from fittings.helpers.change_request_api import (
    REQUEST_MODELS,
    serialize_request,
)
from fittings.helpers.doctrine_changes import (
    cancel_doctrine_change_request,
    change_tier_for,
    pending_doctrine_request_exists,
    with_navy_ships,
)
from fittings.helpers.doctrine_specs import validate_doctrine_values
from fittings.helpers.fitting_changes import (
    build_fitting_payload_from_instance,
    build_refit_payload,
    cancel_fitting_change_request,
    submit_fitting_change_request,
)
from fittings.helpers.fitting_specs import (
    SpecError,
    clean_tags,
    module_types,
    validate_new_fitting,
    validate_refit_eft,
    validate_text,
)
from fittings.helpers.permissions import can_propose_doctrine_change
from fittings.models import (
    PROTECTION_TIER_NON_STRATEGIC,
    ChangeRequestStatus,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveFitting,
    EveFittingModuleSubstitution,
    EveFittingRefit,
    composition_snapshot_for_doctrine,
    capital_order_for_doctrine,
    fleet_roles_for_doctrine,
    default_variants_for_doctrine,
    navy_composition_for_doctrine,
    navy_fleet_roles_for_doctrine,
    location_ids_for_doctrine,
)
from fittings.revisions import changes_directly

MINE_LIMIT = 100


class ProposalConflict(ValueError):
    """The proposal clashes with current state (a pending request, ...)."""


@changes_directly
def propose_new_fitting(user, body) -> tuple[dict, object]:
    """Returns (proposed payload, change request or None for a preview)."""
    values = validate_new_fitting(body.eft_format, body.name, body.description)
    payload = {
        "eft_format": values["eft_format"],
        "description": validate_text(body.description, "Description", 5000),
        "aliases": "",
        "minimum_pod": "",
        "recommended_pod": "",
        "tags": clean_tags(body.tags),
    }
    if body.preview:
        return payload, None
    with transaction.atomic():
        placeholder = EveFitting.objects.create(
            name=values["name"],
            ship_id=values["ship_id"],
            eft_format=values["eft_format"],
            description=payload["description"],
        )
        # Held soft-deleted until the create is approved.
        EveFitting.objects.get(pk=placeholder.pk).delete()
        change_request = submit_fitting_change_request(
            placeholder,
            change_kind="fitting_create",
            payload=payload,
            user=user,
            note=body.note,
        )
    return payload, change_request


def propose_fitting_retirement(user, fitting: EveFitting, note: str = ""):
    return _submit_fitting(
        user,
        fitting,
        "fitting_delete",
        build_fitting_payload_from_instance(fitting),
        note,
    )


def _submit_fitting(user, fitting, kind, payload, note="", refit=None):
    try:
        return submit_fitting_change_request(
            fitting,
            change_kind=kind,
            payload=payload,
            user=user,
            refit=refit,
            note=note,
        )
    except ValueError as exc:
        raise ProposalConflict(str(exc)) from exc


def propose_refit_change(user, fitting: EveFitting, body):
    """Create, update or delete one refit of the fitting."""
    refit = None
    if body.action != "create":
        refit = fitting.refits.filter(pk=body.refit_id).first()
        if refit is None:
            raise SpecError("Unknown refit.")
    if body.action == "delete":
        return _submit_fitting(
            user,
            fitting,
            "refit_delete",
            build_refit_payload(refit),
            body.note,
            refit,
        )
    eft = validate_refit_eft(fitting, body.eft_format)
    name = EveFitting.fitting_name_from_eft(eft)
    taken = EveFittingRefit.objects.filter(base_fitting=fitting, name=name)
    if refit is not None:
        taken = taken.exclude(pk=refit.pk)
    if taken.exists():
        raise SpecError(f"A refit named {name!r} already exists.")
    payload = {
        "name": name,
        "eft_format": eft,
        "description": validate_text(body.description, "Description", 5000),
    }
    if refit is not None and build_refit_payload(refit) == payload:
        raise SpecError("Nothing changed.")
    return _submit_fitting(
        user,
        fitting,
        "refit_update" if refit else "refit_create",
        payload,
        body.note,
        refit,
    )


def propose_substitution_change(user, fitting: EveFitting, body):
    """Add or remove one module substitution of the fitting."""
    if body.preferred_module_id == body.substitute_module_id:
        raise SpecError("A substitute must differ from its module.")
    module_types(body.preferred_module_id, body.substitute_module_id)
    exists = EveFittingModuleSubstitution.objects.filter(
        fitting=fitting,
        preferred_module_id=body.preferred_module_id,
        substitute_module_id=body.substitute_module_id,
    ).exists()
    if body.action == "add" and exists:
        raise SpecError("That substitution already exists.")
    if body.action == "remove" and not exists:
        raise SpecError("That substitution does not exist.")
    payload = {
        "preferred_module_id": body.preferred_module_id,
        "substitute_module_id": body.substitute_module_id,
        "notes": validate_text(body.notes, "Note", 255),
    }
    return _submit_fitting(
        user,
        fitting,
        "substitution_add" if body.action == "add" else "substitution_remove",
        payload,
    )


def doctrine_payload_from_instance(doctrine: EveDoctrine) -> dict:
    return {
        "name": doctrine.name,
        "type": doctrine.type,
        "description": doctrine.description,
        "retired": doctrine.retired,
        "composition": composition_snapshot_for_doctrine(doctrine),
        "fleet_roles": fleet_roles_for_doctrine(doctrine),
        "capital_order": capital_order_for_doctrine(doctrine),
        "location_ids": location_ids_for_doctrine(doctrine),
        "navy_variant": doctrine.navy_variant,
        "default_variants": default_variants_for_doctrine(doctrine),
        "navy_composition": navy_composition_for_doctrine(doctrine),
        "navy_fleet_roles": navy_fleet_roles_for_doctrine(doctrine),
    }


def submit_doctrine_request(
    user, doctrine: EveDoctrine, payload: dict, kind: str, note: str = ""
) -> EveDoctrineChangeRequest:
    """A doctrine change request that always goes to review.

    Unlike ``submit_doctrine_change_request`` an experimental doctrine is
    not applied on the spot: proposals are reviewed at least at the
    non-strategic tier.
    """
    tier = change_tier_for(doctrine, payload) or PROTECTION_TIER_NON_STRATEGIC
    if not can_propose_doctrine_change(user, tier):
        raise PermissionError(
            f"You need fittings.change_doctrine_{tier} to propose this."
        )
    existing = pending_doctrine_request_exists(doctrine)
    if existing:
        raise ProposalConflict(
            f"A pending change request already exists (id={existing.pk})."
        )
    return EveDoctrineChangeRequest.objects.create(
        doctrine=doctrine,
        tier=tier,
        change_kind=kind,
        payload=payload,
        submitted_by=user,
        submit_note=(note or "").strip(),
    )


@changes_directly
def propose_new_doctrine(user, body, location_ids=()):
    """Returns (payload, change request or None for a preview)."""
    payload = with_navy_ships(
        EveDoctrine(),
        validate_doctrine_values(
            body, retired=False, location_ids=location_ids
        ),
    )
    if body.preview:
        return payload, None
    with transaction.atomic():
        placeholder = EveDoctrine.objects.create(
            name=payload["name"],
            type=payload["type"],
            description=payload["description"],
        )
        placeholder.delete()
        placeholder = EveDoctrine.all_objects.get(pk=placeholder.pk)
        change_request = submit_doctrine_request(
            user, placeholder, payload, "doctrine_create", body.note
        )
    return payload, change_request


def propose_doctrine_retirement(user, doctrine: EveDoctrine, note: str = ""):
    payload = doctrine_payload_from_instance(doctrine)
    payload["retired"] = True
    return submit_doctrine_request(
        user, doctrine, payload, "doctrine_retire", note
    )


def mine(user) -> list[dict]:
    """The user's own proposals (every status), newest first.

    Picks the newest ``MINE_LIMIT`` rows across both kinds first and
    serializes only those: each row costs a few queries for its diff.
    """
    picked = []
    for kind, model in REQUEST_MODELS.items():
        queryset = (
            model.objects.filter(submitted_by=user)
            .select_related("submitted_by", "reviewed_by")
            .order_by("-submitted_at")[:MINE_LIMIT]
        )
        picked.extend((row.submitted_at, kind, row) for row in queryset)
    picked.sort(key=lambda item: item[0], reverse=True)
    return [
        serialize_request(user, kind, row)
        for _, kind, row in picked[:MINE_LIMIT]
    ]


def withdraw(user, kind: str, request_id: int):
    """Cancel the user's own pending proposal.

    Returns the request, or None when it does not exist. Raises
    PermissionError for someone else's and ValueError when not pending.
    """
    change_request = REQUEST_MODELS[kind].objects.filter(pk=request_id).first()
    if change_request is None:
        return None
    if change_request.submitted_by_id != user.id:
        raise PermissionError("Only the proposer can withdraw a proposal.")
    if change_request.status != ChangeRequestStatus.PENDING:
        raise ValueError("Only a pending proposal can be withdrawn.")
    if kind == "doctrine":
        cancel_doctrine_change_request(change_request, user)
    else:
        cancel_fitting_change_request(change_request, user)
    change_request.refresh_from_db()
    return change_request


__all__ = [
    "ProposalConflict",
    "mine",
    "propose_doctrine_retirement",
    "propose_fitting_retirement",
    "doctrine_payload_from_instance",
    "propose_new_doctrine",
    "propose_new_fitting",
    "propose_refit_change",
    "propose_substitution_change",
    "submit_doctrine_request",
    "withdraw",
]
