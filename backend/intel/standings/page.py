"""What the Affiliations list and a group's page answer."""

from __future__ import annotations

from collections import defaultdict

from django.db.models import Q
from django.utils import timezone

from intel.affiliations import resolve
from intel.affiliations.merge import merge_blocs
from intel.models import (
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
    IntelGroupRead,
    IntelRecord,
    IntelStanding,
)
from intel.standings import flies_with as flying
from intel.standings.access import Viewer, about, visible_records
from intel.standings.agreements import blue_warning, ended_on, groups_in
from intel.standings.campaign import starting_campaign
from intel.standings.evidence import FIGHTS_DAYS
from intel.standings.groups import is_waiting, read_history
from intel.standings.kills import want
from intel.standings.recommendations import recommendations
from intel.standings.records import records_out
from intel.standings.structures import structure_counts, structures_of

Kind = IntelRecord.Kind
Status = IntelAffiliation.Status


def standings_list(user, viewer: Viewer) -> dict:
    standings = {
        s.entity_id: s for s in IntelStanding.objects.select_related("entity")
    }
    entities = [
        *(s.entity for s in standings.values()),
        *_without_standing(viewer),
    ]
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
    agreements: dict[int, list[dict]] = defaultdict(list)
    for record in (
        visible_records(viewer)
        .filter(kind=Kind.AGREEMENT)
        .select_related("entity")
        .prefetch_related("parties")
        .order_by("created_at")
    ):
        if ended_on(record) is None:
            for party in groups_in(record):
                agreements[party.pk].append(
                    {"agreement": record.agreement, "until": record.until}
                )
    counts = structure_counts(user, records, entities)
    groups = [
        {
            "kind": entity.kind,
            "id": entity.eve_id,
            "name": entity.name,
            "standing": s.standing if s else None,
            "talking_about": s.talking_about if s else "",
            "agreements": agreements.get(entity.pk, []),
            "stagings": stagings.get(entity.pk, []),
            "structures": counts.get(entity.pk, 0),
        }
        for entity in entities
        for s in [standings.get(entity.pk)]
    ]
    groups.sort(key=lambda g: (-g["structures"], g["name"].lower()))
    first_day = viewer.can_edit and not standings
    return {
        "groups": groups,
        "can_edit": viewer.can_edit,
        "campaign": starting_campaign() if first_day else None,
    }


def _without_standing(viewer: Viewer) -> list[IntelEntity]:
    """Groups we saved something about that the viewer can see, and nobody
    set a standing for."""
    seen = visible_records(viewer)
    parties = IntelRecord.parties.through.objects.filter(
        intelrecord_id__in=seen.values("pk")
    )
    return list(
        IntelEntity.objects.filter(
            Q(pk__in=seen.values("entity_id"))
            | Q(pk__in=parties.values("intelentity_id")),
            standing__isnull=True,
        )
    )


def group_page(
    user, viewer: Viewer, entity: IntelEntity, *, queue: bool = True
) -> dict:
    """``queue`` off only looks: the group's kills aren't asked for."""
    standing = (
        IntelStanding.objects.filter(entity=entity).first()
        if entity.pk
        else None
    )
    reading = False
    if viewer.can_fill and entity.pk:
        waiting = read_history(entity) if queue else is_waiting(entity)
        reading = waiting and entity.investigated_at is None
        if queue and standing is None:
            want(entity)
    records = (
        list(
            visible_records(viewer)
            .filter(about(entity))
            .select_related("entity")
            .prefetch_related("parties")
        )
        if entity.pk
        else []
    )
    main = flying.confirmed_main(entity) if viewer.can_edit else None
    structures = structures_of(user, viewer, entity)
    return {
        "kind": entity.kind,
        "id": entity.eve_id,
        "name": entity.name,
        "standing": standing.standing if standing else None,
        "talking_about": standing.talking_about if standing else "",
        "can_edit": viewer.can_edit,
        "adds": viewer.adds,
        "saves_for": viewer.saves_for,
        "reading": reading,
        "main_alliance": main.bloc.anchor.name if main else "",
        "blue_warning": (
            blue_warning(
                entity, [r for r in records if r.kind == Kind.AGREEMENT]
            )
            if viewer.can_edit
            else None
        ),
        "records": records_out(records, viewer),
        "structures": structures,
        "flies_with": flying.flies_with(entity, with_why=viewer.can_edit),
        # That we read a group without a standing is for who fills it in only.
        "fights_in": (
            _fights_in(entity) if standing or viewer.can_fill else None
        ),
        "recommendations": recommendations(user, viewer, entity, structures),
    }


def _fights_in(entity: IntelEntity) -> dict | None:
    """Where they got their kills, and over how many days we know that."""
    if not entity.pk:
        return None
    read = IntelGroupRead.objects.filter(entity=entity).first()
    if read is None or read.read_at is None or not read.fights_in:
        return None
    covered = read.read_at - (read.covered_from or read.read_at)
    return {
        "days": max(1, min(FIGHTS_DAYS, covered.days)),
        "systems": read.fights_in,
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
