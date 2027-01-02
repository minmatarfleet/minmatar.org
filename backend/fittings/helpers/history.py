"""Change history of a fitting or doctrine and restoring an earlier version
(RDY-06).

A restore applies the old values as a NEW change, so history keeps growing
and nothing is overwritten. Fitting admins apply it directly; everyone else
with the propose feature files it as a change request.
"""

from audit.helpers import record_change
from eveonline.models import EveLocation
from eveuniverse.models import EveType
from fittings.eft import parse_eft_header
from fittings.helpers.change_request_api import (
    PLACEMENT_CHOICES,
    doctrine_diffs,
    field_diff,
    fitting_diffs,
    default_variants_text,
    composition_label,
    navy_variant_text,
    placement_choices_text,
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
    EVE_FITTING_VERSIONED_FIELDS,
    ChangeRevision,
    EveDoctrine,
    EveFitting,
    RevisionSource,
)
from fittings.revisions import (
    DELETED,
    DOCTRINE,
    FITTING,
    catch_up,
    changed_fields,
    changing,
    latest_revision,
)

PAGE_SIZE = 50

# What restoring a version puts back. The rest of a fitting (refits, swaps,
# skill corrections, catalog keys) is edited on its own.
RESTORED_FIELDS = {
    FITTING: ("name", *EVE_FITTING_VERSIONED_FIELDS),
    DOCTRINE: (
        "name",
        "type",
        "description",
        "composition",
        "fleet_roles",
        "capital_order",
        "navy_variant",
        "default_variants",
        "navy_composition",
        "navy_fleet_roles",
    ),
}

LABELS = {
    "eft_format": "EFT",
    "ship_id": "ship",
    "known_key": "catalog key",
    "fleet_role": "fleet role guide",
    "capability": "fleet job",
    "substitutions": "module swaps",
    "skill_overrides": "skill corrections",
    "location_ids": "staging locations",
    "navy_variant": "Navy variant",
    "default_variants": "default variant",
    **{field: label for field, (label, _) in PLACEMENT_CHOICES.items()},
}

# Where a snapshot row of each keeps its choice.
PLACEMENT_COLUMNS = {
    "fleet_roles": "fleet_role",
    "capital_order": "capital_order",
    "navy_fleet_roles": "fleet_role",
}

STATUS_LABELS = {"live": "Active", "retired": "Retired", "deleted": "Deleted"}


def fitting_payload_from_revision(
    fitting: EveFitting, revision: ChangeRevision
) -> dict:
    payload = build_fitting_payload_from_instance(fitting)
    payload.update(
        {
            field: revision.snapshot[field]
            for field in EVE_FITTING_VERSIONED_FIELDS
            if field in revision.snapshot
        }
    )
    return payload


def _still_live(composition: dict, live: set) -> dict:
    return {
        role: [i for i in composition.get(role, []) if i in live]
        for role in DOCTRINE_FITTING_ROLES
    }


def doctrine_payload_from_revision(
    doctrine: EveDoctrine, revision: ChangeRevision
) -> dict:
    """Old values; fittings that are gone since are dropped from roles."""
    old = revision.snapshot
    live = set(EveFitting.objects.values_list("pk", flat=True))
    payload = doctrine_payload_from_instance(doctrine)
    payload.update(
        {
            "name": old["name"],
            "type": old["type"],
            "description": old["description"],
            "composition": _still_live(old["composition"], live),
        }
    )
    if "navy_composition" in old:
        payload["navy_composition"] = _still_live(
            old["navy_composition"], live
        )
    # A version from before these were kept says nothing about them.
    for field, column in PLACEMENT_COLUMNS.items():
        if field in old:
            payload[field] = {
                str(row["fitting_id"]): row[column]
                for row in old[field]
                if row["fitting_id"] in live
            }
    if "navy_variant" in old:
        payload["navy_variant"] = old["navy_variant"]
    if "default_variants" in old:
        payload["default_variants"] = {
            location_id: variant
            for location_id, variant in old["default_variants"].items()
            if int(location_id) in payload["location_ids"]
        }
    return payload


# What changed, in words ---------------------------------------------------


class _Names:
    """Names of the ids in these snapshots, one query per kind of id."""

    def __init__(self, snapshots):
        fittings, locations, types = set(), set(), set()
        for snapshot in snapshots:
            for field in ("composition", "navy_composition"):
                for ids in snapshot.get(field, {}).values():
                    fittings.update(ids)
            for field in PLACEMENT_COLUMNS:
                fittings.update(
                    row["fitting_id"] for row in snapshot.get(field, ())
                )
            locations.update(snapshot.get("location_ids", ()))
            locations.update(map(int, snapshot.get("default_variants", ())))
            types.update(
                row["skill_id"] for row in snapshot.get("skill_overrides", ())
            )
            types.update(i for i in [snapshot.get("ship_id")] if i)
            for row in snapshot.get("substitutions", ()):
                types.update((row["preferred_id"], row["substitute_id"]))
        self.fittings = self._of(EveFitting.all_objects, fittings)
        self.locations = self._of(
            EveLocation.all_objects, locations, "location_name"
        )
        self.types = self._of(EveType.objects, types)

    @staticmethod
    def _of(manager, ids, name="name") -> dict:
        if not ids:
            return {}
        return dict(manager.filter(pk__in=ids).values_list("pk", name))


def _override_text(row: dict, names: _Names) -> str:
    skill = names.types.get(row["skill_id"], str(row["skill_id"]))
    what = "removed" if row["action"] == "exclude" else str(row["level"])
    note = f" ({row['note']})" if row.get("note") else ""
    return f"{skill}: {row['tier']} {what}{note}"


def _swap_text(row: dict, names: _Names) -> str:
    preferred, substitute = (
        names.types.get(row[key], str(row[key]))
        for key in ("preferred_id", "substitute_id")
    )
    note = f" ({row['notes']})" if row["notes"] else ""
    return f"{preferred} -> {substitute}{note}"


def _text(field: str, value, names: _Names) -> str:
    if field == "status":
        return STATUS_LABELS[value]
    if field == "type":
        return dict(EveDoctrine.type_choices).get(value, value)
    if field == "ship_id":
        return names.types.get(value, str(value))
    if field == "location_ids":
        return "\n".join(names.locations.get(i, str(i)) for i in value)
    if field == "navy_variant":
        return navy_variant_text(value)
    if field == "default_variants":
        return default_variants_text(value, names.locations)
    if field == "skill_overrides":
        return "\n".join(_override_text(row, names) for row in value)
    if field == "substitutions":
        return "\n".join(_swap_text(row, names) for row in value)
    if field in PLACEMENT_COLUMNS:
        column = PLACEMENT_COLUMNS[field]
        chosen = {row["fitting_id"]: row[column] for row in value}
        return placement_choices_text(field, chosen, names.fittings)
    if isinstance(value, list):
        return "\n".join(value)
    return str(value or "")


def _parts(field: str, value) -> dict:
    """Refits and pods diff one by one: {name: text}."""
    if field == "refits":
        return {
            row["name"]: "\n\n".join(
                text
                for text in (row["eft_format"], row["description"])
                if text
            )
            for row in value
        }
    return {row["name"]: row["pod_format"] or row["name"] for row in value}


def snapshot_diffs(before: dict, after: dict, fields, names) -> list[dict]:
    """The change from one snapshot to another, field by field."""
    diffs = []
    for field in fields:
        old, new = before[field], after[field]
        if field in ("composition", "navy_composition"):
            for role in DOCTRINE_FITTING_ROLES:
                texts = [
                    "\n".join(
                        sorted(
                            names.fittings.get(i, str(i))
                            for i in side.get(role, [])
                        )
                    )
                    for side in (old, new)
                ]
                label = composition_label(field, role)
                diffs.append(field_diff(f"{field}.{role}", label, *texts))
        elif field in ("refits", "pods"):
            old, new = _parts(field, old), _parts(field, new)
            for name in sorted({*old, *new}):
                diffs.append(
                    field_diff(
                        field,
                        f"{field.removesuffix('s')} {name}",
                        old.get(name, ""),
                        new.get(name, ""),
                    )
                )
        else:
            diffs.append(
                field_diff(
                    field,
                    LABELS.get(field, field.replace("_", " ")),
                    _text(field, old, names),
                    _text(field, new, names),
                )
            )
    return [diff for diff in diffs if diff]


def change_history(
    kind: str, object_id: int, before: int | None = None
) -> list[dict]:
    """A page of versions, newest first: who changed what, how and why, and
    what restoring each would change. ``before`` is a version number."""
    catch_up(kind, object_id)
    revisions = ChangeRevision.objects.filter(kind=kind, object_id=object_id)
    if before is not None:
        revisions = revisions.filter(number__lt=before)
    # One more than the page: the last version is compared to it.
    page = list(revisions.order_by("-number")[: PAGE_SIZE + 1])
    latest = latest_revision(kind, object_id)
    current = latest.snapshot if latest else None
    if current and current["status"] == DELETED:
        current = None
    names = _Names(
        [revision.snapshot for revision in page]
        + ([current] if current else [])
    )
    versions = []
    for index, revision in enumerate(page[:PAGE_SIZE]):
        earlier = page[index + 1] if index + 1 < len(page) else None
        restored = [
            field
            for field in RESTORED_FIELDS[kind]
            if current and field in revision.snapshot
        ]
        versions.append(
            {
                "id": revision.pk,
                "version_id": revision.hash[:12],
                "number": revision.number,
                "created_at": revision.created_at.isoformat(),
                "name": revision.name,
                "source": revision.source,
                "actor": revision.actor_name,
                "proposed_by": revision.proposed_by_name,
                "note": revision.note,
                "changes": (
                    snapshot_diffs(
                        earlier.snapshot,
                        revision.snapshot,
                        changed_fields(earlier.snapshot, revision.snapshot),
                        names,
                    )
                    if earlier
                    else []
                ),
                "diffs": (
                    snapshot_diffs(current, revision.snapshot, restored, names)
                    if restored
                    else []
                ),
            }
        )
    return versions


def has_history(kind: str, object_id: int) -> bool:
    return ChangeRevision.objects.filter(
        kind=kind, object_id=object_id
    ).exists()


def revision_of(kind: str, object_id: int, revision_id: int):
    return ChangeRevision.objects.filter(
        kind=kind, object_id=object_id, pk=revision_id
    ).first()


def restore_fitting(user, fitting: EveFitting, row, *, admin: bool, note=""):
    """Returns (diffs, applied, change request or None)."""
    payload = fitting_payload_from_revision(fitting, row)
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
                or f"Restore version {row.number} of {row.created_at:%Y-%m-%d}",
            )
        except ValueError as exc:
            raise ProposalConflict(str(exc)) from exc
        return diffs, False, request
    with changing(
        user,
        RevisionSource.DIRECT,
        note=note or f"Restored version {row.number}",
    ):
        eft_changed = payload["eft_format"] != (fitting.eft_format or "")
        apply_fitting_payload(fitting, payload)
        if eft_changed:
            fitting.refits.update(needs_review=True)
        record_change(
            user,
            f"Restored fitting {fitting.name} (#{fitting.pk}) to the "
            f"version of {row.created_at:%Y-%m-%d %H:%M}",
            screen="doctrines",
        )
    return diffs, True, None


def restore_doctrine(
    user, doctrine: EveDoctrine, row, *, admin: bool, note=""
):
    """Returns (diffs, applied, change request or None)."""
    payload = doctrine_payload_from_revision(doctrine, row)
    if not doctrine_state_changed(doctrine, payload):
        raise SpecError("Nothing changed.")
    check_name_and_type(
        payload["name"],
        payload["type"],
        payload["description"],
        exclude_pk=doctrine.pk if not doctrine.retired else None,
    )
    diffs = doctrine_diffs(doctrine, payload, user)
    if not admin:
        request = submit_doctrine_request(
            user,
            doctrine,
            payload,
            "full",
            note
            or f"Restore version {row.number} of {row.created_at:%Y-%m-%d}",
        )
        return diffs, False, request
    with changing(
        user,
        RevisionSource.DIRECT,
        note=note or f"Restored version {row.number}",
    ):
        apply_doctrine_payload(doctrine, payload)
        record_change(
            user,
            f"Restored doctrine {doctrine.name} (#{doctrine.pk}) to the "
            f"version of {row.created_at:%Y-%m-%d %H:%M}",
            screen="doctrines",
        )
    return diffs, True, None
