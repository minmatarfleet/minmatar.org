"""What the Affiliations list and a group's page answer."""

from __future__ import annotations

from collections import defaultdict

from django.utils import timezone

from intel.affiliations import resolve
from intel.affiliations.merge import merge_blocs
from intel.models import (
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
    IntelRecord,
    IntelStanding,
)
from intel.standings import flies_with as flying
from intel.standings.access import Viewer, visible_records
from intel.standings.campaign import starting_campaign
from intel.standings.groups import read_history
from intel.standings.records import records_out
from intel.standings.structures import structure_counts, structures_of

Kind = IntelRecord.Kind
Status = IntelAffiliation.Status


def standings_list(user, viewer: Viewer) -> dict:
    standings = list(IntelStanding.objects.select_related("entity"))
    entities = [s.entity for s in standings]
    records = list(
        visible_records(viewer).filter(
            entity__in=entities, kind__in=[Kind.STAGING, Kind.STRUCTURE]
        )
    )
    stagings: dict[int, list[str]] = defaultdict(list)
    for record in records:
        names = stagings[record.entity_id]
        if record.kind == Kind.STAGING and record.system_name not in names:
            # The main one is named first.
            main = record.purpose == IntelRecord.Purpose.MAIN
            names.insert(0 if main else len(names), record.system_name)
    counts = structure_counts(user, records, entities)
    groups = [
        {
            "kind": s.entity.kind,
            "id": s.entity.eve_id,
            "name": s.entity.name,
            "standing": s.standing,
            "stagings": stagings.get(s.entity_id, []),
            "structures": counts.get(s.entity_id, 0),
        }
        for s in standings
    ]
    groups.sort(key=lambda g: (-g["structures"], g["name"].lower()))
    first_day = viewer.can_edit and not groups
    return {
        "groups": groups,
        "can_edit": viewer.can_edit,
        "campaign": starting_campaign() if first_day else None,
    }


def group_page(user, viewer: Viewer, entity: IntelEntity) -> dict:
    standing = (
        IntelStanding.objects.filter(entity=entity).first()
        if entity.pk
        else None
    )
    reading = False
    if viewer.can_edit and entity.pk:
        reading = read_history(entity) and entity.investigated_at is None
    records = (
        list(visible_records(viewer).filter(entity=entity))
        if entity.pk
        else []
    )
    main = flying.confirmed_main(entity) if viewer.can_edit else None
    return {
        "kind": entity.kind,
        "id": entity.eve_id,
        "name": entity.name,
        "standing": standing.standing if standing else None,
        "can_edit": viewer.can_edit,
        "reading": reading,
        "main_alliance": main.bloc.anchor.name if main else "",
        "records": records_out(records),
        "structures": structures_of(user, viewer, entity),
        "flies_with": flying.flies_with(entity, with_why=viewer.can_edit),
    }


def main_alliance_problem(entity: IntelEntity, main: IntelEntity) -> str:
    """Why the group can't be put under ``main``; empty when it can.

    A bloc has one level: every reader takes a group that others fly under
    as a main of its own, so a chain would split the blocs it links.
    """
    if main.pk == entity.pk:
        return "A group can't be its own main alliance."
    above = flying.confirmed_main(main)
    if above:
        return (
            f"{main.name} flies under {above.bloc.anchor.name}. "
            "Set that as the main alliance."
        )
    below = IntelAffiliation.objects.filter(
        bloc__anchor=entity, status=Status.CONFIRMED, ended=False
    )
    if below.exists():
        return f"Others fly under {entity.name}. Take them off first."
    return ""


def set_main_alliance(
    entity: IntelEntity, main: IntelEntity | None, user
) -> None:
    """Put the group under ``main``, or under nobody.

    Check ``main_alliance_problem`` first.
    """
    current = flying.confirmed_main(entity)
    decided = {"decided_by": user, "decided_at": timezone.now()}
    if current and main and current.bloc.anchor_id == main.pk:
        return
    if current:
        current.status = Status.REJECTED
        current.decided_by = user
        current.decided_at = decided["decided_at"]
        current.save()
    if main:
        bloc, _ = IntelBloc.objects.get_or_create(
            anchor=main, defaults={"name": main.name, "manual": True}
        )
        # Its own bloc had guesses at most: they move along with it.
        for own in IntelBloc.objects.filter(anchor=entity):
            merge_blocs(own, bloc, user)
        row, created = IntelAffiliation.objects.get_or_create(
            entity=entity,
            bloc=bloc,
            defaults={
                "relation": IntelAffiliation.Relation.MEMBER,
                "status": Status.CONFIRMED,
                "source": IntelAffiliation.Source.MANUAL,
                "confidence": 1.0,
                **decided,
            },
        )
        if not created:
            row.status, row.ended = Status.CONFIRMED, False
            row.decided_by = user
            row.decided_at = decided["decided_at"]
            row.save()
        IntelAffiliation.objects.filter(
            entity=entity, status=Status.SUGGESTED
        ).exclude(pk=row.pk).delete()
    resolve.invalidate()
