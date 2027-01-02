"""What a viewer gets of a group's recommendations, and deciding on them.

Only pilots who fill in a group get any; for the rest there isn't even a
sign that they exist. Confirming saves what was recommended as ordinary
records, and both answers can be undone.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from groups.helpers.feature_access import can_use_feature
from intel.models import (
    IntelEntity,
    IntelGroupRead,
    IntelRecommendationDecision,
    IntelRecord,
    IntelStanding,
)
from intel.standings.access import Viewer, visible_records
from intel.standings.members import standing_of
from intel.standings.structures import STRUCTURE_TYPES, structures_of
from structures.reported import normalise_name

Kind = IntelRecord.Kind
Audience = IntelRecord.Audience
Verdict = IntelRecommendationDecision.Verdict

# A killmail after the decision is new evidence. Other rules read the same
# events every day, so one decision on them stands.
KILL_REASONS = {
    "drill_lost",
    "drill_destroyed",
    "skyhook_lost",
    "offices_destroyed",
}
TIMER_REASONS = {"timer_owner", "timer_defended"}
UNDO_FOR = timedelta(hours=24)
# In a decision's finding: the answer on older kills that it replaced.
REPLACED = "replaced"


class NotRecommended(ValueError):
    """Someone decided on it already, or the kills say something else now."""


def _at(proof: dict) -> datetime:
    return datetime.fromisoformat(proof["at"])


def _after(finding: dict, decision) -> dict | None:
    """What is left of the finding after a decision on it."""
    if decision is None:
        return finding
    if finding["reason"] not in KILL_REASONS:
        return None
    # Newer than what was decided on, not than the decision: a kill made
    # just before it may not have been read by then.
    seen = max(_at(p) for p in decision.finding["proof"])
    proof = [p for p in finding["proof"] if _at(p) > seen]
    return {**finding, "proof": proof} if proof else None


def _spots(finding: dict) -> dict[int | None, str]:
    """location id -> its name, "" when unknown: one entry for each thing."""
    if finding["reason"] == "offices_destroyed":
        return {p["location_id"]: p["place"] for p in finding["proof"]}
    return {None: finding["place"]}


def _place_key(type_id: int, system: str, place: str) -> str:
    """The place to compare by; a name that is only the type tells nothing."""
    name = normalise_name(place, system)
    return "" if name == STRUCTURE_TYPES.get(type_id, "").lower() else name


class _Known:
    """What the viewer already finds on the group's page."""

    def __init__(self, records: list[IntelRecord], structures: list[dict]):
        self.placed = {(r.kind, r.solar_system_id) for r in records}
        self.structures = [
            (
                s["type_id"],
                s["system_name"],
                _place_key(s["type_id"], s["system_name"], s["place"]),
            )
            for s in structures
        ]

    def structure(self, finding: dict, place: str) -> bool:
        name = _place_key(finding["type_id"], finding["system_name"], place)
        return any(
            type_id == finding["type_id"]
            and system == finding["system_name"]
            and (not name or not known or name == known)
            for type_id, system, known in self.structures
        )


def _unknown(finding: dict, known: _Known) -> dict | None:
    """The finding without the spots that are on the page already."""
    if finding["kind"] != Kind.STRUCTURE:
        saved = (finding["kind"], finding["system_id"]) in known.placed
        return None if saved else finding
    left = {
        spot
        for spot, place in _spots(finding).items()
        if not known.structure(finding, place)
    }
    if not left:
        return None
    if finding["reason"] != "offices_destroyed":
        return finding
    return {
        **finding,
        "proof": [p for p in finding["proof"] if p["location_id"] in left],
    }


def _current(user, entity, viewer: Viewer, structures) -> list[dict]:
    """The findings nobody decided on that aren't on the page yet."""
    read = IntelGroupRead.objects.filter(entity=entity).first()
    if read is None:
        return []
    decisions = {
        d.key: d
        for d in IntelRecommendationDecision.objects.filter(entity=entity)
    }
    known = _Known(
        list(visible_records(viewer).filter(entity=entity)), structures
    )
    sees_timers = can_use_feature(user, "structures.timers.view")
    found = []
    for finding in read.findings:
        if finding["reason"] in TIMER_REASONS and not sees_timers:
            continue
        left = _after(finding, decisions.get(finding["key"]))
        left = left and _unknown(left, known)
        if left:
            found.append(left)
    return found


def _out(finding: dict) -> dict:
    spots = _spots(finding)
    return {
        "key": finding["key"],
        "kind": finding["kind"],
        "reason": finding["reason"],
        "type_id": finding["type_id"],
        "type_name": STRUCTURE_TYPES.get(finding["type_id"], ""),
        "system_name": finding["system_name"],
        "places": [place for place in spots.values() if place],
        "count": len(spots),
        "pilots": finding["pilots"],
        "days": finding["days"],
        "name": finding["name"],
        "who": finding["who"],
        "proof": finding["proof"],
    }


def _undoable(viewer: Viewer, decision) -> bool:
    """Not when someone hid what it saved: the line would give it away.
    Recon takes back only their own answers."""
    if not viewer.can_edit and decision.decided_by_id != viewer.user_id:
        return False
    kept = IntelRecord.objects.filter(pk__in=decision.record_ids)
    seen = visible_records(viewer).filter(pk__in=decision.record_ids)
    return kept.count() == seen.count()


def recommendations(
    user, viewer: Viewer, entity: IntelEntity, structures: list[dict]
) -> dict | None:
    """For the group's page; None for who can't decide on them."""
    if not viewer.can_fill or not entity.pk:
        return None
    read = IntelGroupRead.objects.filter(entity=entity).first()
    findings = _current(user, entity, viewer, structures)
    recent = IntelRecommendationDecision.objects.filter(
        entity=entity, decided_at__gte=timezone.now() - UNDO_FOR
    ).order_by("-decided_at")
    sees_timers = can_use_feature(user, "structures.timers.view")
    decided = [
        d
        for d in recent
        if (sees_timers or d.finding["reason"] not in TIMER_REASONS)
        and _undoable(viewer, d)
    ]
    return {
        "ready": read is not None and read.read_at is not None,
        "items": [_out(finding) for finding in findings],
        "decided": [
            {"id": d.id, "verdict": d.verdict, **_out(d.finding)}
            for d in decided
        ],
    }


def starting_audience(entity: IntelEntity, kind: str) -> str:
    """The same choice the Add form starts with."""
    if kind == Kind.STRUCTURE:
        return Audience.ALLIANCE
    standing = standing_of(entity)
    friend = standing and standing.standing == IntelStanding.Standing.FRIEND
    if kind == Kind.STAGING and friend:
        return Audience.ALLIANCE
    return Audience.FLEET_COMMANDERS


def _save_records(entity: IntelEntity, finding: dict, user) -> list[int]:
    kind = finding["kind"]
    structure = kind == Kind.STRUCTURE
    ids = []
    for place in _spots(finding).values():
        record = IntelRecord.objects.create(
            entity=entity,
            kind=kind,
            audience=starting_audience(entity, kind),
            solar_system_id=finding["system_id"],
            system_name=finding["system_name"],
            place=place,
            type_id=finding["type_id"] if structure else None,
            purpose=(
                IntelRecord.Purpose.OTHER if kind == Kind.STAGING else ""
            ),
            created_by=user,
            updated_by=user,
        )
        ids.append(record.id)
    return ids


def _kept(decision) -> dict:
    """An earlier answer, for undoing the one that replaces it."""
    finding = decision.finding
    if decision.decided_at < timezone.now() - UNDO_FOR:
        finding = {k: v for k, v in finding.items() if k != REPLACED}
    return {
        "verdict": decision.verdict,
        "finding": finding,
        "record_ids": decision.record_ids,
        "decided_by_id": decision.decided_by_id,
        "decided_at": decision.decided_at.isoformat(),
    }


def _put_back(entity_id: int, key: str, kept: dict) -> None:
    by = User.objects.filter(pk=kept["decided_by_id"]).first()
    IntelRecommendationDecision.objects.create(
        entity_id=entity_id,
        key=key,
        verdict=kept["verdict"],
        finding=kept["finding"],
        record_ids=kept["record_ids"],
        decided_by=by,
        decided_at=datetime.fromisoformat(kept["decided_at"]),
    )


@transaction.atomic
def decide(
    user, viewer: Viewer, entity: IntelEntity, key: str, verdict: str
) -> None:
    # Two FCs pressing Confirm together must not save it twice.
    IntelEntity.objects.select_for_update().get(pk=entity.pk)
    structures = structures_of(user, viewer, [entity])
    finding = next(
        (
            f
            for f in _current(user, entity, viewer, structures)
            if f["key"] == key
        ),
        None,
    )
    if finding is None:
        raise NotRecommended(key)
    record_ids = (
        _save_records(entity, finding, user)
        if verdict == Verdict.CONFIRMED
        else []
    )
    before = IntelRecommendationDecision.objects.filter(entity=entity, key=key)
    if replaced := before.first():
        finding = {**finding, REPLACED: _kept(replaced)}
    # A new row, so that undoing from an old page can't reach this one.
    before.delete()
    IntelRecommendationDecision.objects.create(
        entity=entity,
        key=key,
        verdict=verdict,
        finding=finding,
        record_ids=record_ids,
        decided_by=user,
        decided_at=timezone.now(),
    )


@transaction.atomic
def undo(viewer: Viewer, decision_id: int) -> bool:
    """Take a decision of the last day back; False when there is none.

    What confirming it saved goes too, unless someone changed it since. An
    earlier answer that it replaced, on older kills, counts again.
    """
    decision = (
        IntelRecommendationDecision.objects.select_for_update()
        .filter(pk=decision_id, decided_at__gte=timezone.now() - UNDO_FOR)
        .first()
    )
    if decision is None or not _undoable(viewer, decision):
        return False
    visible_records(viewer).filter(
        pk__in=decision.record_ids, updated_at__lte=decision.decided_at
    ).delete()
    decision.delete()
    if kept := decision.finding.get(REPLACED):
        _put_back(decision.entity_id, decision.key, kept)
    return True
