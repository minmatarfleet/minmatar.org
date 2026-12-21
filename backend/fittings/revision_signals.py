"""Tell the change history which fitting or doctrine a save touches."""

# Notes left on a row between its signals.
# pylint: disable=protected-access

from django.db.models.signals import (
    m2m_changed,
    post_delete,
    post_save,
    pre_delete,
    pre_save,
)

from fittings.models import (
    EveDoctrine,
    EveDoctrineFitting,
    EveFitting,
    EveFittingModuleSubstitution,
    EveFittingPod,
    EveFittingRefit,
    EveFittingSkillOverride,
)
from fittings.revisions import (
    DOCTRINE,
    FITTING,
    after_change,
    before_change,
)


def _pod_fittings(pod) -> list:
    if pod.pk is None:
        return []
    # After a delete the links are gone: what they were, noted before it.
    if hasattr(pod, "_linked_fittings"):
        return pod._linked_fittings
    links = EveFitting.pods.through.objects.filter(evefittingpod_id=pod.pk)
    return list(links.values_list("evefitting_id", flat=True))


# model: (kind, the ids of the objects a row of it belongs to)
OWNERS = {
    EveFitting: (FITTING, lambda row: [row.pk]),
    EveFittingRefit: (FITTING, lambda row: [row.base_fitting_id]),
    EveFittingModuleSubstitution: (FITTING, lambda row: [row.fitting_id]),
    EveFittingSkillOverride: (FITTING, lambda row: [row.fitting_id]),
    EveFittingPod: (FITTING, _pod_fittings),
    EveDoctrine: (DOCTRINE, lambda row: [row.pk]),
    EveDoctrineFitting: (DOCTRINE, lambda row: [row.doctrine_id]),
}

# Rows that belong to one fitting or doctrine by a foreign key.
PARENTS = {
    EveFittingRefit,
    EveFittingModuleSubstitution,
    EveFittingSkillOverride,
    EveDoctrineFitting,
}

# through model: (kind, model on the owning side, its column)
LINKS = {
    EveFitting.tags.through: (FITTING, EveFitting, "evefitting_id"),
    EveFitting.pods.through: (FITTING, EveFitting, "evefitting_id"),
    EveDoctrine.locations.through: (DOCTRINE, EveDoctrine, "evedoctrine_id"),
}


def _saved(tell, sender, instance):
    kind, owners = OWNERS[sender]
    for object_id in owners(instance):
        if object_id is not None:
            tell(kind, object_id)


def _linked(sender, instance, action, reverse, pk_set, **_kwargs):
    kind, owner, column = LINKS[sender]
    if not reverse:
        ids = [instance.pk]
    elif pk_set is not None:
        ids = pk_set
    else:  # a clear() from the other side doesn't say whose
        other = next(
            f.attname
            for f in sender._meta.fields
            if f.is_relation and f.related_model is not owner
        )
        links = sender.objects.filter(**{other: instance.pk})
        ids = list(links.values_list(column, flat=True))
    tell = before_change if action.startswith("pre_") else after_change
    for object_id in ids:
        tell(kind, object_id)


def before_save(sender, instance, raw=False, **_kwargs):
    if raw:  # loaddata: the hourly check records it once it is complete
        return
    _saved(before_change, sender, instance)
    if sender in PARENTS and instance.pk:
        # A row moved to another parent changes the old one too.
        for stored in sender.objects.filter(pk=instance.pk):
            _saved(before_change, sender, stored)
            instance._moved_from = OWNERS[sender][1](stored)


def before_delete(sender, instance, **_kwargs):
    _saved(before_change, sender, instance)
    if sender is EveFittingPod:
        instance._linked_fittings = _pod_fittings(instance)


def after_save(sender, instance, raw=False, **_kwargs):
    if raw:
        return
    _saved(after_change, sender, instance)
    kind, owners = OWNERS[sender]
    for object_id in instance.__dict__.pop("_moved_from", ()):
        if object_id not in owners(instance):
            after_change(kind, object_id)


def connect() -> None:
    for model in OWNERS:
        for signal, receiver in (
            (pre_save, before_save),
            (post_save, after_save),
            (pre_delete, before_delete),
            (post_delete, after_save),
        ):
            signal.connect(
                receiver,
                sender=model,
                weak=False,
                dispatch_uid=f"fittings.revisions.{id(signal)}.{model.__name__}",
            )
    for through in LINKS:
        m2m_changed.connect(
            _linked,
            sender=through,
            weak=False,
            dispatch_uid=f"fittings.revisions.{through.__name__}",
        )
