"""Submit, apply, and publish doctrine change requests."""

import uuid

from django.db import transaction
from django.utils import timezone

from fittings.models import (
    ChangeRequestStatus,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveDoctrineFitting,
    EveDoctrineHistory,
    DOCTRINE_FITTING_ROLES,
    RevisionSource,
    composition_snapshot_for_doctrine,
    capital_order_for_doctrine,
    fleet_roles_for_doctrine,
    default_variants_for_doctrine,
    location_ids_for_doctrine,
    navy_composition_for_doctrine,
    navy_fleet_roles_for_doctrine,
)
from fittings.helpers.doctrine_variants import (
    NAVY,
    OPEN,
    starting_navy_composition,
)
from fittings.helpers.permissions import (
    can_propose_doctrine_change,
    doctrine_change_tier,
    tier_covers,
)
from fittings.revisions import changing


def build_doctrine_payload_from_form(cleaned_data) -> dict:
    return {
        "name": cleaned_data["name"],
        "type": cleaned_data["type"],
        "description": cleaned_data["description"],
        "retired": bool(cleaned_data.get("retired")),
        "composition": {
            role: sorted(
                f.pk for f in cleaned_data.get(f"{role}_fittings", [])
            )
            for role in DOCTRINE_FITTING_ROLES
        },
        "location_ids": sorted(
            loc.pk for loc in cleaned_data.get("locations", [])
        ),
    }


def _normalized_composition(comp: dict) -> dict:
    return {
        role: sorted(comp.get(role) or []) for role in DOCTRINE_FITTING_ROLES
    }


def _retired_changed(doctrine: EveDoctrine, payload: dict) -> bool:
    # Payloads from before retiring existed carry no key: keep the state.
    if "retired" not in payload:
        return False
    return bool(payload["retired"]) != doctrine.retired


def _payload_fleet_roles(payload: dict) -> dict | None:
    """The roles a payload sets. None when it has no say in them: it is
    older than the roles, or its sender doesn't know them."""
    if payload.get("fleet_roles") is None:
        return None
    composition = _normalized_composition(payload.get("composition") or {})
    listed = {str(i) for ids in composition.values() for i in ids}
    return {
        fitting_id: role
        for fitting_id, role in payload["fleet_roles"].items()
        if role and fitting_id in listed
    }


def _payload_capital_order(payload: dict) -> dict | None:
    """The same for the capitals' order."""
    if payload.get("capital_order") is None:
        return None
    composition = _normalized_composition(payload.get("composition") or {})
    listed = {str(i) for i in composition.get("capitals") or []}
    return {
        fitting_id: place
        for fitting_id, place in payload["capital_order"].items()
        if place and fitting_id in listed
    }


def _payload_default_variants(payload: dict) -> dict | None:
    """The same for each staging's default variant."""
    if payload.get("default_variants") is None:
        return None
    flown_from = {str(i) for i in payload.get("location_ids") or []}
    return {
        location_id: variant
        for location_id, variant in payload["default_variants"].items()
        if variant and location_id in flown_from
    }


def _payload_navy(doctrine: EveDoctrine, payload: dict) -> tuple[dict, dict]:
    """(the Navy list, its fleet roles) once the payload is applied. Empty
    without a Navy variant."""
    on = payload.get("navy_variant")
    if not (doctrine.navy_variant if on is None else on):
        return {}, {}
    composition = payload.get("navy_composition")
    if composition is None and doctrine.navy_variant:
        # Changing the doctrine's own ships leaves the Navy ones alone.
        return (
            navy_composition_for_doctrine(doctrine),
            navy_fleet_roles_for_doctrine(doctrine),
        )
    if composition is None:
        composition = starting_navy_composition(
            _normalized_composition(payload.get("composition") or {})
        )
    composition = _normalized_composition(composition)
    fleet_roles = payload.get("navy_fleet_roles")
    if fleet_roles is None:
        own = _payload_fleet_roles(payload)
        fleet_roles = {
            **(fleet_roles_for_doctrine(doctrine) if own is None else own),
            **navy_fleet_roles_for_doctrine(doctrine),
        }
    listed = {str(i) for ids in composition.values() for i in ids}
    return composition, {
        fitting_id: role
        for fitting_id, role in fleet_roles.items()
        if role and fitting_id in listed
    }


def with_navy_ships(doctrine: EveDoctrine, payload: dict) -> dict:
    """The payload with its Navy list spelled out, so reviewers see the ships
    a new Navy variant starts with. One that says nothing about the Navy ships
    stays silent: they may change while it waits."""
    if (
        payload.get("navy_variant", doctrine.navy_variant)
        == doctrine.navy_variant
        and payload.get("navy_composition") is None
        and payload.get("navy_fleet_roles") is None
    ):
        return payload
    composition, fleet_roles = _payload_navy(doctrine, payload)
    if not composition:
        return payload
    return {
        **payload,
        "navy_composition": composition,
        "navy_fleet_roles": fleet_roles,
    }


def doctrine_state_changed(doctrine: EveDoctrine, payload: dict) -> bool:
    if (doctrine.name, doctrine.type, doctrine.description) != (
        payload["name"],
        payload["type"],
        payload["description"],
    ):
        return True
    if _retired_changed(doctrine, payload):
        return True
    if _normalized_composition(
        composition_snapshot_for_doctrine(doctrine)
    ) != _normalized_composition(payload.get("composition") or {}):
        return True
    fleet_roles = _payload_fleet_roles(payload)
    if fleet_roles is not None and fleet_roles != fleet_roles_for_doctrine(
        doctrine
    ):
        return True
    capital_order = _payload_capital_order(payload)
    if (
        capital_order is not None
        and capital_order != capital_order_for_doctrine(doctrine)
    ):
        return True
    if payload.get("navy_variant") not in (None, doctrine.navy_variant):
        return True
    if _payload_navy(doctrine, payload) != (
        navy_composition_for_doctrine(doctrine),
        navy_fleet_roles_for_doctrine(doctrine),
    ):
        return True
    default_variants = _payload_default_variants(payload)
    if (
        default_variants is not None
        and default_variants != default_variants_for_doctrine(doctrine)
    ):
        return True
    if location_ids_for_doctrine(doctrine) != sorted(
        payload.get("location_ids") or []
    ):
        return True
    return False


def _stored_doctrine(doctrine: EveDoctrine) -> EveDoctrine | None:
    """
    The saved row. The admin hands over an instance that already carries
    the form's values, so history and tiers must read the database.
    """
    if not doctrine.pk:
        return None
    # Soft-deleted doctrines stay addressable so a removal can be undone.
    return EveDoctrine.all_objects.filter(pk=doctrine.pk).first()


def _write_doctrine_history_if_needed(doctrine: EveDoctrine, payload: dict):
    stored = _stored_doctrine(doctrine)
    if stored is None or not stored.latest_version:
        return
    if not doctrine_state_changed(stored, payload):
        return
    EveDoctrineHistory.objects.create(
        doctrine=stored,
        superseded_version_id=stored.latest_version,
        name=stored.name,
        type=stored.type,
        description=stored.description,
        composition=composition_snapshot_for_doctrine(stored),
        location_ids=location_ids_for_doctrine(stored),
    )
    doctrine.latest_version = str(uuid.uuid4())


def change_tier_for(doctrine: EveDoctrine, payload: dict) -> str | None:
    """Review tier for applying payload to doctrine (None = applies now)."""
    stored = _stored_doctrine(doctrine)
    return doctrine_change_tier(
        stored.type if stored else None, payload.get("type", "")
    )


def validate_payload_matches_request_tier(
    doctrine: EveDoctrine, payload: dict, tier: str
) -> None:
    """
    A request can only be approved at a tier that covers both the live type
    and the proposed one (SEC-2): a lower-tier approver never publishes a
    change to, or out of, a more protected category.
    """
    needed = change_tier_for(doctrine, payload)
    if not tier_covers(tier, needed):
        raise ValueError(
            f"Payload doctrine type '{payload.get('type')}' needs a "
            f"'{needed}' review, not '{tier}'."
        )


def _require_pending_change_request(change_request) -> None:
    if change_request.status != ChangeRequestStatus.PENDING:
        raise ValueError(
            f"Change request {change_request.pk} is not pending "
            f"(status={change_request.status})."
        )


def _rows_for(composition: dict, fleet_roles: dict, capital_order=None):
    """{(list, fitting id): (fleet role, capital order)}."""
    return {
        (role, fitting_id): (
            fleet_roles.get(str(fitting_id), ""),
            (
                (capital_order or {}).get(str(fitting_id), "")
                if role == "capitals"
                else ""
            ),
        )
        for role, fitting_ids in composition.items()
        for fitting_id in fitting_ids
    }


def wanted_placements(doctrine: EveDoctrine, payload: dict):
    """[(list, fitting id, variant, fleet role, capital order)]. A ship both
    variants have in the same list and role is one row."""
    fleet_roles = _payload_fleet_roles(payload)
    if fleet_roles is None:
        fleet_roles = fleet_roles_for_doctrine(doctrine)
    capital_order = _payload_capital_order(payload)
    if capital_order is None:
        capital_order = capital_order_for_doctrine(doctrine)
    own = _rows_for(
        _normalized_composition(payload.get("composition") or {}),
        fleet_roles,
        capital_order,
    )
    navy_composition, navy_fleet_roles = _payload_navy(doctrine, payload)
    navy = _rows_for(navy_composition, navy_fleet_roles)
    wanted = []
    for key, (fleet_role, order) in own.items():
        shared = key in navy and navy[key][0] == fleet_role
        if shared:
            del navy[key]
        variant = "" if shared or not navy_composition else OPEN
        wanted.append((*key, variant, fleet_role, order))
    for key, (fleet_role, order) in navy.items():
        wanted.append((*key, NAVY, fleet_role, order))
    return wanted


def place_fittings(doctrine: EveDoctrine, wanted) -> None:
    """Make the doctrine's placements these, keeping the rows that stay."""
    existing = {}
    for link in EveDoctrineFitting.objects.filter(doctrine=doctrine).order_by(
        "pk"
    ):
        existing.setdefault((link.role, link.fitting_id), []).append(link)
    for role, fitting_id, *chosen in wanted:
        links = existing.get((role, fitting_id))
        link = (
            links.pop(0)
            if links
            else EveDoctrineFitting(
                doctrine=doctrine, fitting_id=fitting_id, role=role
            )
        )
        if link.pk and chosen == [
            link.variant,
            link.fleet_role,
            link.capital_order,
        ]:
            continue
        link.variant, link.fleet_role, link.capital_order = chosen
        link.save()
    for links in existing.values():
        for link in links:
            link.delete()


@transaction.atomic
def apply_doctrine_payload(doctrine: EveDoctrine, payload: dict):
    _write_doctrine_history_if_needed(doctrine, payload)
    # Read before the switch and the placements change: what the payload
    # leaves out stays as it is now.
    wanted = wanted_placements(_stored_doctrine(doctrine) or doctrine, payload)

    doctrine.name = payload["name"]
    doctrine.type = payload["type"]
    doctrine.description = payload["description"]
    if payload.get("navy_variant") is not None:
        doctrine.navy_variant = payload["navy_variant"]
    default_variants = _payload_default_variants(payload)
    if default_variants is not None:
        doctrine.default_variants = default_variants
    if not doctrine.latest_version:
        doctrine.latest_version = str(uuid.uuid4())
    # A plain save restores a soft-deleted row. Keep it removed unless this
    # payload says to bring it back.
    doctrine.save_without_versioning(keep_deleted=True)
    if "retired" in payload:
        if payload["retired"]:
            if doctrine.deleted is None:
                doctrine.delete()
        elif doctrine.deleted is not None:
            doctrine.undelete()

    place_fittings(doctrine, wanted)
    doctrine.locations.set(payload.get("location_ids") or [])


def pending_doctrine_request_exists(
    doctrine: EveDoctrine,
) -> EveDoctrineChangeRequest | None:
    return (
        EveDoctrineChangeRequest.objects.filter(
            doctrine=doctrine,
            status=ChangeRequestStatus.PENDING,
        )
        .order_by("-submitted_at")
        .first()
    )


def submit_doctrine_change_request(
    doctrine: EveDoctrine,
    payload: dict,
    user,
    *,
    ensure_doctrine_row: bool = False,
    note: str = "",
) -> EveDoctrineChangeRequest | None:
    tier = change_tier_for(doctrine, payload)
    if tier is None:
        with changing(user, RevisionSource.DIRECT, note=note):
            apply_doctrine_payload(doctrine, payload)
        return None

    if not can_propose_doctrine_change(user, tier):
        raise PermissionError(
            f"You need fittings.change_doctrine_{tier} to propose this change."
        )

    if ensure_doctrine_row and not doctrine.pk:
        doctrine.name = payload["name"]
        doctrine.type = payload["type"]
        doctrine.description = payload["description"]
        if not doctrine.latest_version:
            doctrine.latest_version = str(uuid.uuid4())
        doctrine.save_without_versioning()

    if doctrine.pk:
        existing = pending_doctrine_request_exists(doctrine)
        if existing:
            raise ValueError(
                f"A pending change request already exists (id={existing.pk})."
            )

    return EveDoctrineChangeRequest.objects.create(
        doctrine=doctrine,
        tier=tier,
        change_kind="full",
        payload=payload,
        submitted_by=user,
        submit_note=note.strip(),
    )


@transaction.atomic
def approve_doctrine_change_request(
    change_request: EveDoctrineChangeRequest,
    user,
    review_note: str = "",
) -> EveDoctrine:
    change_request = EveDoctrineChangeRequest.objects.select_for_update().get(
        pk=change_request.pk
    )
    _require_pending_change_request(change_request)
    validate_payload_matches_request_tier(
        change_request.doctrine, change_request.payload, change_request.tier
    )
    if change_request.change_kind == "doctrine_create":
        taken = EveDoctrine.objects.filter(
            name=change_request.payload["name"]
        ).exclude(pk=change_request.doctrine_id)
        if taken.exists():
            raise ValueError("A doctrine with that name already exists.")
    with changing(user, RevisionSource.REQUEST, change_request=change_request):
        apply_doctrine_payload(change_request.doctrine, change_request.payload)
        change_request.status = ChangeRequestStatus.APPROVED
        change_request.reviewed_by = user
        change_request.reviewed_at = timezone.now()
        change_request.review_note = review_note or ""
        change_request.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "review_note",
            ]
        )
    return change_request.doctrine


@transaction.atomic
def reject_doctrine_change_request(
    change_request: EveDoctrineChangeRequest,
    user,
    review_note: str = "",
):
    change_request = EveDoctrineChangeRequest.objects.select_for_update().get(
        pk=change_request.pk
    )
    _require_pending_change_request(change_request)
    change_request.status = ChangeRequestStatus.REJECTED
    change_request.reviewed_by = user
    change_request.reviewed_at = timezone.now()
    change_request.review_note = review_note or ""
    change_request.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        ]
    )


@transaction.atomic
def cancel_doctrine_change_request(
    change_request: EveDoctrineChangeRequest,
    user,
):
    change_request = EveDoctrineChangeRequest.objects.select_for_update().get(
        pk=change_request.pk
    )
    _require_pending_change_request(change_request)
    change_request.status = ChangeRequestStatus.CANCELLED
    change_request.reviewed_by = user
    change_request.reviewed_at = timezone.now()
    change_request.save(update_fields=["status", "reviewed_by", "reviewed_at"])
