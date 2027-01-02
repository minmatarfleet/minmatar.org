"""Who may edit/review doctrines and fittings on the site, and the diffs."""

import difflib

from eveuniverse.models import EveType

from eveonline.models import EveLocation
from fittings.eft import item_quantities, parse_eft_header
from fittings.capital_order import CapitalOrder
from fittings.fleet_role import FleetRole
from fittings.variant import DoctrineVariant
from fittings.helpers.permissions import (
    can_approve_doctrine_request,
    can_approve_fitting_request,
)
from fittings.models import (
    DOCTRINE_FITTING_ROLE_LABELS,
    DOCTRINE_FITTING_ROLES,
    EVE_FITTING_VERSIONED_FIELDS,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveFitting,
    EveFittingChangeRequest,
    composition_snapshot_for_doctrine,
    capital_order_for_doctrine,
    default_variants_for_doctrine,
    fleet_roles_for_doctrine,
    location_ids_for_doctrine,
    navy_composition_for_doctrine,
    navy_fleet_roles_for_doctrine,
)
from groups.helpers.feature_access import can_use_feature
from structures.stagings import known_location_ids

TIER_PERMISSIONS = (
    "fittings.change_doctrine_non_strategic",
    "fittings.change_doctrine_strategic",
    "fittings.change_doctrine_fitting_non_strategic",
    "fittings.change_doctrine_fitting_strategic",
    "fittings.approve_doctrine_non_strategic",
    "fittings.approve_doctrine_strategic",
    "fittings.approve_doctrine_fitting_non_strategic",
    "fittings.approve_doctrine_fitting_strategic",
)

# What a reviewer can set on a fit in a doctrine: payload key, then the
# label of the change and the choices.
PLACEMENT_CHOICES = {
    "fleet_roles": ("fleet role", FleetRole),
    "capital_order": ("capital order", CapitalOrder),
    "navy_fleet_roles": ("Navy fleet role", FleetRole),
}

REQUEST_MODELS = {
    "fitting": EveFittingChangeRequest,
    "doctrine": EveDoctrineChangeRequest,
}


def can_edit_doctrines(user) -> bool:
    """May open the editor and the review queue (propose or approve)."""
    if user is None or not user.is_active:
        return False
    if user.is_superuser:
        return True
    if can_use_feature(user, "fittings.doctrine.propose"):
        return True
    if can_use_feature(user, "fittings.doctrine.approve"):
        return True
    return any(user.has_perm(perm) for perm in TIER_PERMISSIONS)


def can_review_request(user, kind: str, tier: str) -> bool:
    if kind == "doctrine":
        return can_approve_doctrine_request(user, tier)
    return can_approve_fitting_request(user, tier)


def text_diff(current: str, proposed: str) -> list[dict]:
    """Line diff as [{kind: add|del|same, text}]."""
    cur = current.splitlines()
    new = proposed.splitlines()
    lines = []
    matcher = difflib.SequenceMatcher(a=cur, b=new, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            lines.extend({"kind": "same", "text": t} for t in cur[i1:i2])
            continue
        lines.extend({"kind": "del", "text": t} for t in cur[i1:i2])
        lines.extend({"kind": "add", "text": t} for t in new[j1:j2])
    return lines


def field_diff(field: str, label: str, current: str, proposed: str):
    if current == proposed:
        return None
    return {
        "field": field,
        "label": label,
        "lines": text_diff(current, proposed),
    }


def _as_text(value) -> str:
    if isinstance(value, (list, tuple)):
        return "\n".join(str(v) for v in value)
    return str(value or "")


def fitting_diffs(fitting: EveFitting, payload: dict) -> list[dict]:
    diffs = []
    for field in EVE_FITTING_VERSIONED_FIELDS:
        current = (
            fitting.tag_slugs() if field == "tags" else getattr(fitting, field)
        )
        proposed = payload.get(field, current)
        if field == "tags":
            current = sorted(current or [])
            proposed = sorted(proposed or [])
        row = field_diff(
            field,
            "EFT" if field == "eft_format" else field.replace("_", " "),
            _as_text(current),
            _as_text(proposed),
        )
        if row:
            diffs.append(row)
    return diffs


def _doctrine_type_text(value) -> str:
    return dict(EveDoctrine.type_choices).get(value, _as_text(value))


def _doctrine_status_text(retired: bool) -> str:
    return "Retired" if retired else "Active"


def placement_choices_text(field: str, chosen: dict, names: dict) -> str:
    """One line per fit a reviewer set something on."""
    _, choices = PLACEMENT_CHOICES[field]
    return "\n".join(
        sorted(
            f"{names.get(int(fitting_id), fitting_id)}: "
            f"{choices(choice).label}"
            for fitting_id, choice in chosen.items()
        )
    )


def _placement_choices_diff(
    field: str, before: dict, after: dict
) -> dict | None:
    names = dict(
        EveFitting.all_objects.filter(
            pk__in={int(i) for i in (*before, *after)}
        ).values_list("pk", "name")
    )
    return field_diff(
        field,
        PLACEMENT_CHOICES[field][0],
        placement_choices_text(field, before, names),
        placement_choices_text(field, after, names),
    )


def navy_variant_text(on: bool | None) -> str:
    return "On" if on else "Off"


def default_variants_text(chosen: dict, names: dict) -> str:
    """One line per staging: "Amamake - Keepstar: Navy"."""
    return "\n".join(
        sorted(
            f"{names.get(int(location_id), location_id)}: "
            f"{DoctrineVariant(variant).label}"
            for location_id, variant in chosen.items()
        )
    )


def _default_variants_diff(doctrine: EveDoctrine, after: dict) -> dict | None:
    before = default_variants_for_doctrine(doctrine)
    # Only those that change: the rest may be stagings the viewer can't know.
    changed = {i for i in {*before, *after} if before.get(i) != after.get(i)}
    before = {i: v for i, v in before.items() if i in changed}
    after = {i: v for i, v in after.items() if i in changed}
    names = dict(
        EveLocation.all_objects.filter(
            pk__in={int(i) for i in (*before, *after)}
        ).values_list("pk", "location_name")
    )
    return field_diff(
        "default_variants",
        "default variant",
        default_variants_text(before, names),
        default_variants_text(after, names),
    )


def _location_diffs(before, after, viewer) -> list[dict]:
    """The locations added and removed. One the viewer may not know about,
    such as a campaign's deployment, is never named."""
    before, after = set(before), set(after)
    changed = before ^ after
    if not changed:
        return []
    names = dict(
        EveLocation.all_objects.filter(
            pk__in=known_location_ids(viewer, changed)
        ).values_list("pk", "location_name")
    )
    return [
        _lines_diff(
            "location_ids",
            "staging locations",
            *(
                sorted(
                    names.get(i, "A hidden or retired location") for i in side
                )
                for side in (before - after, after - before)
            ),
        )
    ]


def composition_label(field: str, role: str) -> str:
    """ "Core", or "Navy: Core" for a list of the Navy variant."""
    label = DOCTRINE_FITTING_ROLE_LABELS[role]
    return f"Navy: {label}" if field == "navy_composition" else label


def _composition_diffs(field: str, before: dict, after: dict) -> list[dict]:
    names = dict(
        EveFitting.all_objects.filter(
            pk__in={
                i
                for side in (before, after)
                for ids in side.values()
                for i in ids or []
            }
        ).values_list("pk", "name")
    )
    rows = [
        field_diff(
            f"{field}.{role}",
            composition_label(field, role),
            *(
                _as_text(
                    sorted(names.get(i, str(i)) for i in side.get(role) or [])
                )
                for side in (before, after)
            ),
        )
        for role in DOCTRINE_FITTING_ROLES
    ]
    return [row for row in rows if row]


def navy_ships_after(doctrine: EveDoctrine, payload: dict) -> tuple:
    """(Navy list, its fleet roles) the payload leaves the doctrine with."""
    if payload.get("navy_variant") is False:
        return {}, {}
    before = (
        navy_composition_for_doctrine(doctrine),
        navy_fleet_roles_for_doctrine(doctrine),
    )
    return tuple(
        before[index] if payload.get(field) is None else payload[field]
        for index, field in enumerate(("navy_composition", "navy_fleet_roles"))
    )


def _navy_ships_diffs(doctrine: EveDoctrine, payload: dict) -> list[dict]:
    composition, fleet_roles = navy_ships_after(doctrine, payload)
    row = _placement_choices_diff(
        "navy_fleet_roles",
        navy_fleet_roles_for_doctrine(doctrine),
        fleet_roles,
    )
    return _composition_diffs(
        "navy_composition",
        navy_composition_for_doctrine(doctrine),
        composition,
    ) + ([row] if row else [])


def doctrine_diffs(
    doctrine: EveDoctrine, payload: dict, viewer=None
) -> list[dict]:
    """What the payload changes, as ``viewer`` may know it."""
    diffs = []
    for field in ("name", "type", "description"):
        current, proposed = getattr(doctrine, field), payload.get(field)
        if field == "type":
            current = _doctrine_type_text(current)
            proposed = _doctrine_type_text(proposed)
        row = field_diff(field, field, _as_text(current), _as_text(proposed))
        if row:
            diffs.append(row)
    if "retired" in payload:
        row = field_diff(
            "retired",
            "status",
            _doctrine_status_text(doctrine.retired),
            _doctrine_status_text(bool(payload["retired"])),
        )
        if row:
            diffs.append(row)
    diffs += _composition_diffs(
        "composition",
        composition_snapshot_for_doctrine(doctrine),
        payload.get("composition") or {},
    )
    for field, current in (
        ("fleet_roles", fleet_roles_for_doctrine),
        ("capital_order", capital_order_for_doctrine),
    ):
        if payload.get(field) is None:
            continue
        row = _placement_choices_diff(field, current(doctrine), payload[field])
        if row:
            diffs.append(row)
    if payload.get("navy_variant") is not None:
        row = field_diff(
            "navy_variant",
            "Navy variant",
            navy_variant_text(doctrine.navy_variant),
            navy_variant_text(payload["navy_variant"]),
        )
        if row:
            diffs.append(row)
    if payload.get("default_variants") is not None:
        row = _default_variants_diff(doctrine, payload["default_variants"])
        if row:
            diffs.append(row)
    current = location_ids_for_doctrine(doctrine)
    return (
        diffs
        + _location_diffs(
            current, payload.get("location_ids", current) or [], viewer
        )
        + _navy_ships_diffs(doctrine, payload)
    )


def _name(user) -> str | None:
    return user.username if user else None


def _lines_diff(field: str, label: str, removed=(), added=()) -> dict:
    lines = [{"kind": "del", "text": text} for text in removed]
    lines += [{"kind": "add", "text": text} for text in added]
    return {"field": field, "label": label, "lines": lines}


def _module_names(*type_ids) -> dict:
    return dict(
        EveType.objects.filter(pk__in=type_ids).values_list("pk", "name")
    )


def fitting_create_diffs(payload: dict) -> list[dict]:
    """Every proposed field of a NEW fitting, as additions."""
    rows = (
        field_diff(
            field,
            "EFT" if field == "eft_format" else field.replace("_", " "),
            "",
            _as_text(payload.get(field)),
        )
        for field in EVE_FITTING_VERSIONED_FIELDS
    )
    return [row for row in rows if row]


def _fitting_request_diffs(target: EveFitting, change_request) -> list[dict]:
    kind, payload = change_request.change_kind, change_request.payload
    if kind == "fitting_create":
        return fitting_create_diffs(payload)
    if kind == "fitting_delete":
        return [_lines_diff("status", "status", ["Active"], ["Retired"])]
    if kind in ("refit_create", "refit_update", "refit_delete"):
        refit = change_request.refit
        # A new refit is a variant of its fit: show what it swaps, not the
        # whole fit as added.
        base = target if kind == "refit_create" else refit
        current = base.eft_format if base else ""
        proposed = "" if kind == "refit_delete" else payload["eft_format"]
        label = f"refit {payload.get('name') or (refit.name if refit else '')}"
        row = field_diff("refit", label, current, proposed)
        return [row] if row else []
    if kind in ("substitution_add", "substitution_remove"):
        names = _module_names(
            payload["preferred_module_id"], payload["substitute_module_id"]
        )
        text = (
            f"{names.get(payload['preferred_module_id'], '?')} -> "
            f"{names.get(payload['substitute_module_id'], '?')}"
        )
        add = kind == "substitution_add"
        return [
            _lines_diff(
                "substitution",
                "module substitution",
                [] if add else [text],
                [text] if add else [],
            )
        ]
    return fitting_diffs(target, payload)


def _doctrine_request_diffs(
    target: EveDoctrine, change_request, viewer
) -> list:
    payload = change_request.payload
    if change_request.change_kind != "doctrine_create":
        return doctrine_diffs(target, payload, viewer)
    # The placeholder row already carries the proposed values: diff the
    # payload against an empty doctrine instead.
    diffs = []
    for field in ("name", "type", "description"):
        value = payload.get(field)
        if field == "type":
            value = _doctrine_type_text(value)
        row = field_diff(field, field, "", _as_text(value))
        if row:
            diffs.append(row)
    names = dict(
        EveFitting.all_objects.filter(
            pk__in={
                i
                for ids in (payload.get("composition") or {}).values()
                for i in ids
            }
        ).values_list("pk", "name")
    )
    for role in DOCTRINE_FITTING_ROLES:
        ids = (payload.get("composition") or {}).get(role) or []
        row = field_diff(
            f"composition.{role}",
            DOCTRINE_FITTING_ROLE_LABELS[role],
            "",
            _as_text(sorted(names.get(i, str(i)) for i in ids)),
        )
        if row:
            diffs.append(row)
    diffs += _location_diffs([], payload.get("location_ids") or [], viewer)
    for field in PLACEMENT_CHOICES:
        row = _placement_choices_diff(field, {}, payload.get(field) or {})
        if row:
            diffs.append(row)
    return diffs


def serialize_request(user, kind: str, change_request) -> dict:
    if kind == "doctrine":
        target = EveDoctrine.all_objects.get(pk=change_request.doctrine_id)
        diffs = _doctrine_request_diffs(target, change_request, user)
    else:
        target = EveFitting.all_objects.get(pk=change_request.fitting_id)
        diffs = _fitting_request_diffs(target, change_request)
    pending = change_request.status == "pending"
    reviewer = can_review_request(user, kind, change_request.tier)
    return {
        "kind": kind,
        "id": change_request.pk,
        "target_id": target.pk,
        "target_name": target.name,
        "status": change_request.status,
        "tier": change_request.tier,
        "change_kind": change_request.change_kind,
        "submitted_by": _name(change_request.submitted_by),
        "submitted_at": change_request.submitted_at.isoformat(),
        "reviewed_by": _name(change_request.reviewed_by),
        "reviewed_at": (
            change_request.reviewed_at.isoformat()
            if change_request.reviewed_at
            else None
        ),
        "review_note": change_request.review_note,
        "submit_note": getattr(change_request, "submit_note", ""),
        "submitted_via": change_request.submitted_via,
        "can_review": pending and reviewer,
        "can_cancel": pending
        and (change_request.submitted_by_id == user.id or reviewer),
        "diffs": diffs,
    }


def eft_ship_matches(fitting: EveFitting, eft: str) -> bool:
    """The edited EFT must stay on the fit's current hull."""
    return parse_eft_header(eft)[0] == parse_eft_header(fitting.eft_format)[0]


def unknown_eft_items(eft: str) -> list[str]:
    """Item names below the EFT header that match no EveType, sorted.

    Names match exactly, as EVE and pyfa copy them (the hull is checked
    by ``eft_ship_matches``).
    """
    ship, _ = parse_eft_header(eft)
    names = {name for name in item_quantities(eft) if name != ship}
    known = set(
        EveType.objects.filter(name__in=names).values_list("name", flat=True)
    )
    return sorted(names - known)
