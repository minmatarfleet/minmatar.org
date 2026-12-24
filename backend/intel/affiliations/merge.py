"""Moving one bloc into another."""

from __future__ import annotations

from django.db import transaction

from intel.models import IntelAffiliation, IntelBloc


def merge_blocs(source: IntelBloc, target: IntelBloc, user) -> None:
    """Move ``source``'s rows to ``target``, its anchor included, and drop it.

    Where ``target`` already has a row for the same subject, that row is
    kept. The caller invalidates the resolve map.
    """
    with transaction.atomic():
        taken = set(
            IntelAffiliation.objects.filter(bloc=target).values_list(
                "entity_id", flat=True
            )
        )
        if target.anchor_id:
            taken.add(target.anchor_id)
        IntelAffiliation.objects.filter(bloc=source).exclude(
            entity_id__in=taken
        ).update(bloc=target)
        if source.anchor_id and source.anchor_id not in taken:
            IntelAffiliation.objects.create(
                entity_id=source.anchor_id,
                bloc=target,
                relation=IntelAffiliation.Relation.ALT,
                status=IntelAffiliation.Status.CONFIRMED,
                source=IntelAffiliation.Source.MANUAL,
                confidence=1.0,
                decided_by=user,
                note=f"Merged from {source.name}",
            )
        if source.notes and source.notes not in target.notes:
            target.notes = "\n\n".join(
                filter(None, [target.notes, source.notes])
            )
        target.manual = True
        target.save()
        source.delete()
