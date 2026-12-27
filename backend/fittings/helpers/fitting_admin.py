"""Direct (no review) fitting changes for fitting admins (RDY-01, 03, 04).

Every function writes an audit entry (who and what). Content changes go
through ``apply_fitting_payload`` so they are versioned in the fitting's
history exactly like an approved change request.
"""

from django.db import transaction

from audit.helpers import record_change
from fittings.helpers.fitting_changes import (
    apply_fitting_payload,
    build_fitting_payload_from_instance,
)
from fittings.helpers.fitting_specs import (
    MAX_NOTE_LENGTH,
    MAX_POD_LENGTH,
    MAX_REFITS,
    MAX_SUBSTITUTIONS,
    SpecError,
    clean_tags,
    module_types,
    never_approved,
    validate_fitting_eft_edit,
    validate_new_fitting,
    validate_refit_eft,
    validate_text,
)
from fittings.models import (
    ChangeRequestStatus,
    EveFitting,
    EveFittingModuleSubstitution,
    EveFittingPod,
    EveFittingRefit,
    EveFittingSkillOverride,
    RevisionSource,
)
from fittings.revisions import (
    ASSISTANT_NOTE,
    FITTING,
    before_change,
    changes_directly,
    changing,
)
from eveuniverse.models import EveType


def _pods(pod_ids) -> list[EveFittingPod]:
    ids = set(pod_ids or [])
    pods = list(EveFittingPod.objects.filter(pk__in=ids))
    if len(pods) != len(ids):
        raise SpecError("Unknown pod.")
    return pods


def _sync_refits(fitting: EveFitting, refits) -> None:
    if len(refits) > MAX_REFITS:
        raise SpecError("Too many refits.")
    wanted = {}
    for refit in refits:
        eft = validate_refit_eft(fitting, refit.eft_format)
        description = validate_text(refit.description, "Description", 5000)
        name = EveFitting.fitting_name_from_eft(eft)
        if name in wanted:
            raise SpecError(f"Two refits are named {name!r}.")
        wanted[name] = (eft, description)
    existing = {r.name: r for r in fitting.refits.all()}
    for name, refit in existing.items():
        if name not in wanted:
            refit.delete()
    for name, (eft, description) in wanted.items():
        refit = existing.get(name) or EveFittingRefit(base_fitting=fitting)
        refit.name = name
        refit.eft_format = eft
        refit.description = description
        refit.needs_review = False
        refit.save()


def _sync_substitutions(fitting: EveFitting, substitutions) -> None:
    if len(substitutions) > MAX_SUBSTITUTIONS:
        raise SpecError("Too many module substitutions.")
    pairs = {}
    for sub in substitutions:
        if sub.preferred_module_id == sub.substitute_module_id:
            raise SpecError("A substitute must differ from its module.")
        key = (sub.preferred_module_id, sub.substitute_module_id)
        pairs[key] = validate_text(sub.notes, "Note", 255)
    module_types(*{i for key in pairs for i in key})
    keep = set(pairs)
    for row in fitting.module_substitutions.all():
        if (row.preferred_module_id, row.substitute_module_id) not in keep:
            row.delete()
    for (preferred, substitute), notes in pairs.items():
        EveFittingModuleSubstitution.objects.update_or_create(
            fitting=fitting,
            preferred_module_id=preferred,
            substitute_module_id=substitute,
            defaults={"notes": notes},
        )


def _apply_extras(fitting: EveFitting, spec) -> None:
    """Pods, refits and substitutions of a create or edit."""
    if spec.pod_ids is not None:
        fitting.pods.set(_pods(spec.pod_ids))
    if spec.refits is not None:
        _sync_refits(fitting, spec.refits)
    if spec.substitutions is not None:
        _sync_substitutions(fitting, spec.substitutions)


def _pod_text(spec, field: str, current: str = "") -> str:
    value = getattr(spec, field)
    if value is None:
        return current
    return validate_text(value, "Pod", MAX_POD_LENGTH)


@changes_directly
@transaction.atomic
def admin_create_fitting(user, spec) -> EveFitting:
    values = validate_new_fitting(spec.eft_format, spec.name, spec.description)
    fitting = EveFitting.objects.create(
        name=values["name"],
        ship_id=values["ship_id"],
        eft_format=values["eft_format"],
        description=validate_text(spec.description, "Description", 5000),
        minimum_pod=_pod_text(spec, "minimum_pod"),
        recommended_pod=_pod_text(spec, "recommended_pod"),
    )
    fitting.set_tag_slugs(clean_tags(spec.tags), write_history=False)
    _apply_extras(fitting, spec)
    record_change(
        user,
        f"Created fitting {fitting.name} (#{fitting.pk})",
        screen="doctrines",
    )
    return fitting


@changes_directly
@transaction.atomic
def admin_update_fitting(user, fitting: EveFitting, spec) -> EveFitting:
    fitting = EveFitting.objects.select_for_update().get(pk=fitting.pk)
    eft = validate_fitting_eft_edit(fitting, spec.eft_format, spec.name)
    payload = build_fitting_payload_from_instance(fitting)
    payload.update(
        {
            "eft_format": eft,
            "description": validate_text(
                spec.description, "Description", 5000
            ),
            "minimum_pod": _pod_text(spec, "minimum_pod", fitting.minimum_pod),
            "recommended_pod": _pod_text(
                spec, "recommended_pod", fitting.recommended_pod
            ),
        }
    )
    if spec.tags is not None:
        payload["tags"] = clean_tags(spec.tags)
    eft_changed = eft != (fitting.eft_format or "")
    apply_fitting_payload(fitting, payload)
    if eft_changed:
        fitting.refits.update(needs_review=True)
    _apply_extras(fitting, spec)
    record_change(
        user,
        f"Edited fitting {fitting.name} (#{fitting.pk})",
        screen="doctrines",
    )
    return fitting


def change_fitting_tags(
    user, fitting_id: int, *, add=(), remove=(), assistant: bool = False
) -> tuple[str, list[str]]:
    """(name, tags) after adding and removing tags. No review: tags place a
    fit on the site and don't change what pilots fly."""
    note = ASSISTANT_NOTE if assistant else ""
    with changing(user, RevisionSource.DIRECT, note=note):
        return _change_tags(user, fitting_id, add, remove, note)


def _change_tags(user, fitting_id, add, remove, note):
    fitting = (
        EveFitting.objects.select_for_update().filter(pk=fitting_id).first()
    )
    if fitting is None:
        raise SpecError(f"Fitting not found: {fitting_id}")
    old = fitting.tag_slugs()
    new = clean_tags((set(old) | set(add)) - set(remove))
    if new == old:
        return fitting.name, old
    fitting.set_tag_slugs(new)
    # A waiting edit holds every field, tags included: approving one that
    # doesn't change them must not bring the old ones back.
    for request in fitting.change_requests.select_for_update().filter(
        status=ChangeRequestStatus.PENDING
    ):
        held = request.payload.get("tags")
        if held is not None and sorted(held) == old:
            request.payload["tags"] = new
            request.save(update_fields=["payload"])
    record_change(
        user,
        f"Set the tags of fitting {fitting.name} (#{fitting.pk}): "
        + (", ".join(new) or "none")
        + (f". {note}" if note else ""),
        screen="doctrines",
    )
    return fitting.name, new


@changes_directly
@transaction.atomic
def admin_retire_fitting(user, fitting: EveFitting) -> None:
    fitting.delete()
    record_change(
        user,
        f"Retired fitting {fitting.name} (#{fitting.pk})",
        screen="doctrines",
    )


@changes_directly
@transaction.atomic
def admin_restore_fitting(user, fitting: EveFitting) -> EveFitting:
    """Bring a retired fitting back. Never a proposal that was not approved."""
    if never_approved(fitting):
        raise SpecError("That fitting was never approved.")
    if EveFitting.objects.filter(name=fitting.name).exists():
        raise SpecError(f"A fitting named {fitting.name!r} already exists.")
    fitting.undelete()
    record_change(
        user,
        f"Restored fitting {fitting.name} (#{fitting.pk})",
        screen="doctrines",
    )
    return fitting


@changes_directly
@transaction.atomic
def admin_set_skill_overrides(
    user, fitting: EveFitting, overrides, capability: str | None
) -> EveFitting:
    """Replace the fitting's skill overrides (and fleet job when given)."""
    fitting = EveFitting.objects.select_for_update().get(pk=fitting.pk)
    # bulk_create below sends no signal.
    before_change(FITTING, fitting.pk)
    old_capability = fitting.capability
    old_overrides = fitting.skill_override_snapshot()
    skills = {
        t.id: t
        for t in EveType.objects.filter(
            id__in={o.skill_id for o in overrides},
            eve_group__eve_category_id=16,
        )
    }
    seen = set()
    rows = []
    for override in overrides:
        if override.skill_id not in skills:
            raise SpecError(f"Unknown skill: {override.skill_id}.")
        key = (override.skill_id, override.tier)
        if key in seen:
            raise SpecError("A skill can have one override per tier.")
        seen.add(key)
        row = EveFittingSkillOverride(
            fitting=fitting,
            skill=skills[override.skill_id],
            action=override.action,
            tier=override.tier,
            level=override.level,
            note=validate_text(override.note, "Note", 255),
            updated_by=user,
        )
        try:
            row.clean()
        except Exception as exc:  # pylint: disable=broad-except
            raise SpecError(
                "; ".join(getattr(exc, "messages", [str(exc)]))
            ) from exc
        rows.append(row)
    if capability is not None:
        valid = {
            value
            for value, _ in EveFitting._meta.get_field("capability").choices
        } | {""}
        if capability not in valid:
            raise SpecError("Unknown fleet job.")
        fitting.capability = capability
        fitting.save(update_fields=["capability"])
    fitting.skill_overrides.all().delete()
    EveFittingSkillOverride.objects.bulk_create(rows)
    if (
        fitting.capability != old_capability
        or fitting.skill_override_snapshot() != old_overrides
    ):
        fitting.record_requirement_change(old_capability, old_overrides)
    record_change(
        user,
        f"Edited skill overrides of {fitting.name} (#{fitting.pk})",
        screen="doctrines",
    )
    return fitting


__all__ = [
    "MAX_NOTE_LENGTH",
    "admin_create_fitting",
    "admin_restore_fitting",
    "admin_retire_fitting",
    "admin_set_skill_overrides",
    "admin_update_fitting",
]
