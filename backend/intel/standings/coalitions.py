"""Making, changing and breaking up a coalition.

An alliance that joins brings its agreements along, and from then on the
coalition's standing counts. One that leaves has no standing until someone
gives it one. Every change locks the alliances' rows, as saving an agreement
does (``records.save``), so that an agreement can't be saved on an alliance
that just joined.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from safedelete.config import DELETED_VISIBLE

from intel.affiliations.names import know_groups
from intel.models import (
    IntelCoalitionMember,
    IntelEntity,
    IntelGroupRead,
    IntelRecord,
    IntelStanding,
)
from intel.standings import flies_with as flying
from intel.standings.access import Viewer, visible_records
from intel.standings.agreements import ended_on, groups_in
from intel.standings.groups import EsiUnavailable, entity_for, is_us
from intel.standings.members import COALITION, alliances_in, coalition_of

logger = logging.getLogger(__name__)

MIN_ALLIANCES = 2
MAX_ALLIANCES = 60
MAX_NAME = 60
CHANGED = "Someone else changed this. Load the page again."
TOO_FEW = "A coalition has at least two alliances."


class CoalitionError(ValueError):
    """The coalition can't be saved; the message says why."""


@dataclass(frozen=True)
class Form:
    """What an editor filled in."""

    name: str
    standing: str
    # In order.
    alliance_ids: list[int]
    # None keeps the line of a developing one.
    talking_about: str | None = None
    # Those in it when the form was opened; none for a new one.
    was_alliance_ids: list[int] | None = None


def _name(form: Form, coalition: IntelEntity | None) -> str:
    name = " ".join(form.name.split())[:MAX_NAME]
    if not name:
        raise CoalitionError("Give the coalition a name.")
    same = IntelEntity.objects.filter(kind=COALITION, name__iexact=name)
    if same.exclude(pk=coalition.pk if coalition else None).exists():
        raise CoalitionError(f"There's already a coalition called {name}.")
    return name


def _alliances(form: Form) -> list[IntelEntity]:
    ids = list(dict.fromkeys(form.alliance_ids))
    if len(ids) < MIN_ALLIANCES:
        raise CoalitionError(TOO_FEW)
    if len(ids) > MAX_ALLIANCES:
        raise CoalitionError(
            f"A coalition has at most {MAX_ALLIANCES} alliances."
        )
    know_groups("alliance", ids)
    found = []
    for eve_id in ids:
        if is_us("alliance", eve_id):
            raise CoalitionError("We can't be in one of their coalitions.")
        # The search found it, so without a name EVE didn't answer.
        entity = entity_for("alliance", eve_id)
        if entity is None:
            raise EsiUnavailable()
        found.append(entity)
    return found


def lock(entities: list[IntelEntity]) -> None:
    """Hold their rows until the transaction ends, in one order."""
    wanted = {entity.pk for entity in entities}
    held = list(
        IntelEntity.objects.select_for_update()
        .filter(pk__in=wanted)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    if len(held) != len(wanted):
        raise CoalitionError(CHANGED)


def _set_standing(coalition: IntelEntity, form: Form, user) -> None:
    defaults = {"standing": form.standing, "set_by": user}
    if form.standing != IntelStanding.Standing.DEVELOPING:
        defaults["talking_about"] = ""
    elif form.talking_about is not None:
        defaults["talking_about"] = " ".join(form.talking_about.split())
    IntelStanding.objects.update_or_create(entity=coalition, defaults=defaults)


def _every_record():
    """Removed ones too: ``all_objects`` alone finds them, and then leaves
    them out of an ``update``."""
    return IntelRecord.all_objects.all(force_visibility=DELETED_VISIBLE)


def _agreements_naming(entity_ids: set[int]) -> list[IntelRecord]:
    """Every agreement that names one of them, removed ones included, held
    until the transaction ends. Someone may be saving one right now, so they
    are read once they are held."""
    shared = IntelRecord.parties.through.objects.filter(
        intelentity_id__in=entity_ids
    )
    found = list(
        _every_record()
        .filter(kind=IntelRecord.Kind.AGREEMENT)
        .filter(
            Q(entity_id__in=entity_ids)
            | Q(pk__in=shared.values("intelrecord_id"))
        )
        .values_list("pk", flat=True)
    )
    held = (
        _every_record()
        .select_for_update()
        .filter(pk__in=found)
        .order_by("pk")
        .prefetch_related("entity", "parties")
    )
    return [
        record
        for record in held
        if entity_ids & {group.pk for group in groups_in(record)}
    ]


def _bring_agreements(coalition: IntelEntity, joined: set[int]) -> None:
    """What holds with an alliance that joins now holds with them all.

    Those the editor can't see too: nothing may tell them, so no answer
    says how many there were. Ended ones stay with the alliance.
    """
    for record in _agreements_naming(joined):
        if record.deleted or ended_on(record):
            continue
        gone = {*joined, coalition.pk}
        others = [e for e in record.parties.all() if e.pk not in gone]
        if record.entity_id not in gone:
            others.append(record.entity)
        # Not a change to the agreement: who wrote it last stays.
        IntelRecord.objects.filter(pk=record.pk).update(entity=coalition)
        record.parties.set(others)
        # An alliance that leaves doesn't take it back, and the editor may
        # not have seen it: this says where it came from.
        logger.info(
            "Agreement %s of %s moved to coalition %s",
            record.pk,
            sorted(joined & {g.pk for g in groups_in(record)}),
            coalition.pk,
        )


def _leave(entity_ids: set[int]) -> None:
    """No standing until someone gives it one. What we read of its kills is
    kept for a week, as for a group that someone opened."""
    IntelStanding.objects.filter(entity_id__in=entity_ids).delete()
    IntelGroupRead.objects.filter(entity_id__in=entity_ids).update(
        wanted_at=timezone.now()
    )


def _set_alliances(
    coalition: IntelEntity, alliances: list[IntelEntity]
) -> None:
    taken = (
        IntelCoalitionMember.objects.filter(entity__in=alliances)
        .exclude(coalition=coalition)
        .select_related("entity", "coalition")
        .first()
    )
    if taken:
        raise CoalitionError(
            f"{taken.entity.name} is in {taken.coalition.name}. Take it out "
            "of there first."
        )
    before = {e.pk for e in alliances_in(coalition)}
    after = {e.pk for e in alliances}
    IntelCoalitionMember.objects.filter(coalition=coalition).delete()
    IntelCoalitionMember.objects.bulk_create(
        IntelCoalitionMember(coalition=coalition, entity=entity, position=at)
        for at, entity in enumerate(alliances)
    )
    if before - after:
        _leave(before - after)
    if after - before:
        _bring_agreements(coalition, after - before)


def make(form: Form, user) -> IntelEntity:
    name, alliances = _name(form, None), _alliances(form)
    try:
        with transaction.atomic():
            lock(alliances)
            coalition = IntelEntity.objects.create(
                kind=COALITION,
                # Its own pk, known once it is saved.
                eve_id=-1 - secrets.randbelow(2**62),
                name=name,
            )
            coalition.eve_id = coalition.pk
            coalition.save(update_fields=["eve_id", "updated_at"])
            _set_alliances(coalition, alliances)
            _set_standing(coalition, form, user)
    except IntegrityError as error:
        raise CoalitionError(CHANGED) from error
    return coalition


def change(coalition: IntelEntity, form: Form, user) -> None:
    name, alliances = _name(form, coalition), _alliances(form)
    try:
        with transaction.atomic():
            lock([coalition, *alliances, *alliances_in(coalition)])
            there = {e.eve_id for e in alliances_in(coalition)}
            if there != set(form.was_alliance_ids or []):
                raise CoalitionError(CHANGED)
            IntelEntity.objects.filter(pk=coalition.pk).update(
                name=name, updated_at=timezone.now()
            )
            _set_alliances(coalition, alliances)
            _set_standing(coalition, form, user)
    except IntegrityError as error:
        raise CoalitionError(CHANGED) from error


def take_out(coalition: IntelEntity, entity: IntelEntity) -> None:
    with transaction.atomic():
        lock([coalition, entity])
        alliances = alliances_in(coalition)
        staying = [e for e in alliances if e.pk != entity.pk]
        if len(staying) == len(alliances):
            return
        if len(staying) < MIN_ALLIANCES:
            raise CoalitionError(f"{TOO_FEW} Break it up instead.")
        _set_alliances(coalition, staying)


def break_up(coalition: IntelEntity) -> None:
    """Its agreements go on with each of its alliances. The rest of what was
    saved about it goes to the first one."""
    with transaction.atomic():
        alliances = alliances_in(coalition)
        lock([coalition, *alliances])
        if alliances != alliances_in(coalition):
            raise CoalitionError(CHANGED)
        first, *rest = alliances
        for record in _agreements_naming({coalition.pk}):
            others = {
                e.pk: e
                for e in [record.entity, *record.parties.all(), *rest]
                if e.pk not in (coalition.pk, first.pk)
            }
            _every_record().filter(pk=record.pk).update(entity=first)
            record.parties.set(others.values())
        _every_record().filter(entity=coalition).update(entity=first)
        _leave({e.pk for e in alliances})
        coalition.delete()


def options(viewer: Viewer, alliance_ids: list[int]) -> dict:
    """For the form, with these picked so far: who flies with the first
    one, and whose agreement would cover them all."""
    picked = {
        e.eve_id: e
        for e in IntelEntity.objects.filter(
            kind=IntelEntity.Kind.ALLIANCE, eve_id__in=alliance_ids
        )
    }
    first = picked.get(alliance_ids[0]) if alliance_ids else None
    rows = flying.flies_with(first, with_why=True) if first else []
    taken = set(
        IntelCoalitionMember.objects.filter(
            entity__eve_id__in=[row["id"] for row in rows]
        ).values_list("entity__eve_id", flat=True)
    )
    offered = [
        {"id": row["id"], "name": row["name"], "share": row["share"]}
        for row in rows
        if row["kind"] == IntelEntity.Kind.ALLIANCE
        and row["id"] not in taken
        and row["id"] not in alliance_ids
        and not is_us("alliance", row["id"])
    ]
    offered.sort(key=lambda row: -(row["share"] or 0))
    return {
        "flies_with": first.name if first else "",
        "offered": offered[: MAX_ALLIANCES - len(alliance_ids)],
        "agreements": _with_agreements(viewer, picked, alliance_ids),
    }


def _with_agreements(
    viewer: Viewer, picked: dict[int, IntelEntity], order: list[int]
) -> list[str]:
    """Those picked that bring an agreement this viewer can see."""
    agreed = {
        group.pk
        for record in visible_records(viewer)
        .filter(kind=IntelRecord.Kind.AGREEMENT)
        .select_related("entity")
        .prefetch_related("parties")
        if ended_on(record) is None
        for group in groups_in(record)
    }
    return [
        picked[i].name
        for i in dict.fromkeys(order)
        if i in picked
        and picked[i].pk in agreed
        and coalition_of(picked[i]) is None
    ]
