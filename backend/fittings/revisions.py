"""The change history of fittings and doctrines: capture, catch up, verify.

Every change ends as one ``ChangeRevision`` in the same transaction, so a
change that can't be recorded isn't made. Three layers make sure of it:

1. ``changing(user, source, ...)`` wraps a site action. The signals in
   ``fittings.revision_signals`` note which fittings and doctrines it
   touches, and leaving the block writes one revision each, with who, how
   and why.
2. Code that saves outside such a block is recorded by the signals at once,
   without a person.
3. What no signal sees (raw SQL, ``QuerySet.update``, a migration) is
   recorded as "outside the site's code" before the next change to that
   object, or by the hourly ``fittings.tasks.check_change_history``.

docs/fittings.md, "Change history", explains the design.
"""

from __future__ import annotations

import hashlib
import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import timedelta, timezone as dt_timezone
from functools import wraps

from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone

from eveonline.models import EveLocation
from fittings.models import (
    ChangeHead,
    ChangeRequestStatus,
    ChangeRevision,
    DOCTRINE_FITTING_ROLES,
    EveDoctrine,
    EveFitting,
    RevisionKind,
    RevisionSource,
)
from fittings.variant import DoctrineVariant

logger = logging.getLogger(__name__)

FITTING = RevisionKind.FITTING.value
DOCTRINE = RevisionKind.DOCTRINE.value

LIVE, RETIRED, DELETED = "live", "retired", "deleted"

# An older history row and the approval that wrote it are this close.
LEGACY_MATCH = timedelta(seconds=10)

# The note of a direct change made through an assistant: how, not why.
ASSISTANT_NOTE = "With an AI assistant"


NAVY = DoctrineVariant.NAVY
OPEN = DoctrineVariant.OPEN

# Snapshots ----------------------------------------------------------------


def fittings_for_snapshot():
    """Every fitting, retired ones too, with what a snapshot reads."""
    return EveFitting.all_objects.prefetch_related(
        "tags",
        "pods",
        "refits",
        "skill_overrides",
        "module_substitutions",
    )


def doctrines_for_snapshot():
    return EveDoctrine.all_objects.prefetch_related(
        "evedoctrinefitting_set",
        # The links, not the locations: retiring a location is no change to
        # the doctrine.
        Prefetch(
            "locations", EveLocation.all_objects.all(), to_attr="all_locations"
        ),
    )


OBJECTS = {FITTING: fittings_for_snapshot, DOCTRINE: doctrines_for_snapshot}


def _status(row) -> str:
    return LIVE if row.deleted is None else RETIRED


def _sorted(rows) -> list:
    return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))


def _fitting_snapshot(fitting: EveFitting) -> dict:
    return {
        "name": fitting.name,
        "status": _status(fitting),
        "ship_id": fitting.ship_id,
        "eft_format": fitting.eft_format,
        "description": fitting.description,
        "aliases": fitting.aliases or "",
        "known_key": fitting.known_key or "",
        "fleet_role": fitting.fleet_role or "",
        "minimum_pod": fitting.minimum_pod,
        "recommended_pod": fitting.recommended_pod,
        "capability": fitting.capability,
        "tags": sorted(tag.slug for tag in fitting.tags.all()),
        "pods": _sorted(
            {"name": pod.name, "pod_format": pod.pod_format}
            for pod in fitting.pods.all()
        ),
        "refits": _sorted(
            {
                "name": refit.name,
                "eft_format": refit.eft_format,
                "description": refit.description,
            }
            for refit in fitting.refits.all()
        ),
        "substitutions": _sorted(
            {
                "preferred_id": swap.preferred_module_id,
                "substitute_id": swap.substitute_module_id,
                "notes": swap.notes,
            }
            for swap in fitting.module_substitutions.all()
        ),
        "skill_overrides": _sorted(
            {
                "skill_id": override.skill_id,
                "action": override.action,
                "tier": override.tier,
                "level": override.level,
                "note": override.note,
            }
            for override in fitting.skill_overrides.all()
        ),
    }


def _doctrine_snapshot(doctrine: EveDoctrine) -> dict:
    composition = {role: [] for role in DOCTRINE_FITTING_ROLES}
    fleet_roles, capital_order = [], []
    navy_composition, navy_fleet_roles = {}, []
    for placement in doctrine.evedoctrinefitting_set.all():
        if doctrine.navy_variant and placement.variant != OPEN:
            navy_composition.setdefault(placement.role, []).append(
                placement.fitting_id
            )
            if placement.fleet_role:
                navy_fleet_roles.append(
                    {
                        "fitting_id": placement.fitting_id,
                        "list": placement.role,
                        "fleet_role": placement.fleet_role,
                    }
                )
        if placement.variant == NAVY:
            continue
        composition.setdefault(placement.role, []).append(placement.fitting_id)
        if placement.fleet_role:
            fleet_roles.append(
                {
                    "fitting_id": placement.fitting_id,
                    "list": placement.role,
                    "fleet_role": placement.fleet_role,
                }
            )
        if placement.capital_order:
            capital_order.append(
                {
                    "fitting_id": placement.fitting_id,
                    "capital_order": placement.capital_order,
                }
            )
    return {
        "name": doctrine.name,
        "status": _status(doctrine),
        "type": doctrine.type,
        "description": doctrine.description,
        "composition": {
            role: sorted(ids) for role, ids in composition.items()
        },
        "fleet_roles": _sorted(fleet_roles),
        "capital_order": _sorted(capital_order),
        "location_ids": sorted(
            location.pk for location in doctrine.all_locations
        ),
        "navy_variant": doctrine.navy_variant,
        "default_variants": dict(doctrine.default_variants or {}),
        "navy_composition": {
            role: sorted(ids) for role, ids in navy_composition.items()
        },
        "navy_fleet_roles": _sorted(navy_fleet_roles),
    }


def snapshot_of(row) -> dict:
    """Everything recorded about a fitting or doctrine, as it is stored."""
    if isinstance(row, EveFitting):
        return _fitting_snapshot(row)
    return _doctrine_snapshot(row)


# Writing ------------------------------------------------------------------


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def revision_hash(revision: ChangeRevision) -> str:
    created_at = revision.created_at.astimezone(dt_timezone.utc)
    return hashlib.sha256(
        _canonical(
            [
                revision.kind,
                revision.object_id,
                revision.number,
                revision.name,
                revision.snapshot,
                revision.changes,
                revision.source,
                revision.actor_id,
                revision.actor_name,
                revision.change_request_id,
                revision.proposed_by_name,
                revision.note,
                created_at.isoformat(timespec="microseconds"),
                revision.previous_hash,
            ]
        ).encode()
    ).hexdigest()


def changed_fields(before: dict, after: dict) -> list[str]:
    """Fields that differ. An older revision may not know all of them."""
    return [
        name
        for name, value in after.items()
        if name in before and before[name] != value
    ]


def latest_revision(kind: str, object_id: int) -> ChangeRevision | None:
    return (
        ChangeRevision.objects.filter(kind=kind, object_id=object_id)
        .order_by("-number")
        .first()
    )


def _append(
    kind: str,
    object_id: int,
    snapshot: dict,
    previous: ChangeRevision | None,
    source: str,
    **details,
) -> ChangeRevision:
    # The head, not the newest row: when rows were removed the gap stays, and
    # the hourly check keeps reporting it.
    head = ChangeHead.objects.filter(kind=kind, object_id=object_id).first()
    revision = ChangeRevision(
        kind=kind,
        object_id=object_id,
        number=head.number + 1 if head else 1,
        name=snapshot["name"],
        snapshot=snapshot,
        changes=(
            changed_fields(previous.snapshot, snapshot) if previous else []
        ),
        source=source,
        previous_hash=head.hash if head else "",
        **{"created_at": timezone.now(), **details},
    )
    revision.hash = revision_hash(revision)
    revision.save(force_insert=True)
    ChangeHead.objects.update_or_create(
        kind=kind,
        object_id=object_id,
        defaults={"number": revision.number, "hash": revision.hash},
    )
    return revision


def _never_approved(row) -> bool:
    """A placeholder of a proposal: soft-deleted until it is approved."""
    creates = row.change_requests.filter(change_kind=_CREATE_KINDS[type(row)])
    return (
        row.deleted is not None
        and creates.exists()
        and not creates.filter(status=ChangeRequestStatus.APPROVED).exists()
    )


_CREATE_KINDS = {EveFitting: "fitting_create", EveDoctrine: "doctrine_create"}


def _locked(kind: str, object_id: int):
    """The row with its snapshot relations, locked so that two changes to
    one object number their revisions one after the other."""
    model = EveFitting if kind == FITTING else EveDoctrine
    model.all_objects.select_for_update().filter(pk=object_id).first()
    return OBJECTS[kind]().filter(pk=object_id).first()


def _user_details(user) -> dict:
    if not getattr(user, "pk", None):
        return {}
    return {"actor_id": user.pk, "actor_name": user.username}


def request_details(change_request) -> dict:
    proposer = change_request.submitted_by
    return {
        "change_request_id": change_request.pk,
        "proposed_by_name": proposer.username if proposer else "",
        "note": change_request.submit_note,
    }


@transaction.atomic
def record(kind: str, object_id: int, source: str, **details) -> bool:
    """Write the object's state as a revision. False if it is unchanged."""
    return _record_row(
        kind,
        object_id,
        _locked(kind, object_id),
        latest_revision(kind, object_id),
        source,
        **details,
    )


def _record_row(
    kind, object_id, row, previous, source: str, **details
) -> bool:
    if row is None:
        # Deleted for good: its last state, and that it is gone.
        if previous is None or previous.snapshot["status"] == DELETED:
            return False
        snapshot = {**previous.snapshot, "status": DELETED}
    elif previous is None and _never_approved(row):
        return False
    else:
        snapshot = snapshot_of(row)
    if previous is not None and previous.snapshot == snapshot:
        return False
    _append(kind, object_id, snapshot, previous, source, **details)
    return True


def _with_added_fields(latest: ChangeRevision, row) -> ChangeRevision:
    """Snapshots may have grown a field since the latest one. That is no
    change to the object, so it gets a version that says so."""
    snapshot = snapshot_of(row) if row else {}
    added = {
        name: value
        for name, value in snapshot.items()
        if name not in latest.snapshot
    }
    if not added:
        return latest
    return _append(
        latest.kind,
        latest.object_id,
        {**latest.snapshot, **added},
        latest,
        RevisionSource.BASELINE,
        note=f"Now also recorded: {', '.join(added)}",
    )


@transaction.atomic
def catch_up(kind: str, object_id: int) -> bool:
    """Record a state the history doesn't have yet: the first one, or one
    written by something the signals don't see. True for the latter."""
    row = _locked(kind, object_id)
    latest = latest_revision(kind, object_id)
    if latest is not None:
        latest = _with_added_fields(latest, row)
        return _record_row(
            kind, object_id, row, latest, RevisionSource.OUTSIDE
        )
    if row is None or _never_approved(row):
        return False
    if ChangeHead.objects.filter(kind=kind, object_id=object_id).exists():
        # Every version was removed: go on from the head, so it shows.
        return record(kind, object_id, RevisionSource.OUTSIDE)
    _append(
        kind,
        object_id,
        snapshot_of(row),
        _import_legacy(kind, row),
        RevisionSource.BASELINE,
    )
    return False


# The older history --------------------------------------------------------


def _legacy_snapshot(kind: str, row) -> dict:
    if kind == DOCTRINE:
        return {
            "name": row.name,
            "type": row.type,
            "description": row.description,
            "composition": {
                role: sorted((row.composition or {}).get(role) or [])
                for role in DOCTRINE_FITTING_ROLES
            },
            "location_ids": sorted(row.location_ids or []),
        }
    snapshot = {
        "name": row.name,
        "ship_id": row.ship_id,
        "eft_format": row.eft_format,
        "description": row.description,
        "aliases": row.aliases or "",
        "minimum_pod": row.minimum_pod,
        "recommended_pod": row.recommended_pod,
        "tags": sorted(row.tags or []),
    }
    # Most older rows left these two out, stored as blank.
    if row.capability:
        snapshot["capability"] = row.capability
    if row.skill_overrides:
        snapshot["skill_overrides"] = _sorted(row.skill_overrides)
    return snapshot


def _legacy_request(row, started_at) -> dict:
    """Who made the change that began at this time, from its approval."""
    approved = (
        row.change_requests.filter(
            status=ChangeRequestStatus.APPROVED,
            reviewed_at__range=(
                started_at - LEGACY_MATCH,
                started_at + LEGACY_MATCH,
            ),
        )
        .select_related("submitted_by", "reviewed_by")
        .first()
    )
    if approved is None:
        return {}
    return {
        **request_details(approved),
        **_user_details(approved.reviewed_by),
    }


def _import_legacy(kind: str, row) -> ChangeRevision | None:
    """Copy the older history. It stored each state when it was replaced;
    a revision starts when its state did. The last one began when the newest
    row was stored, and has only the fields the older history followed: who
    changed the others, or when, is not known."""
    history = list(row.version_history.order_by("created_at", "pk"))
    if not history:
        return None
    states = [_legacy_snapshot(kind, old) for old in history]
    now = snapshot_of(row)
    states.append({name: now[name] for name in states[-1]})
    starts = [row.created_at, *(old.created_at for old in history)]
    previous = None
    for snapshot, started_at in zip(states, starts):
        previous = _append(
            kind,
            row.pk,
            snapshot,
            previous,
            RevisionSource.LEGACY,
            created_at=started_at,
            **_legacy_request(row, started_at),
        )
    return previous


# Who is changing what -----------------------------------------------------


@dataclass
class _Change:
    source: str
    details: dict
    parent: "_Change | None"
    touched: dict = field(default_factory=dict)

    def covers(self, key) -> bool:
        return key in self.touched or bool(
            self.parent and self.parent.covers(key)
        )


_current: ContextVar[_Change | None] = ContextVar(
    "fittings_change", default=None
)


@contextmanager
def changing(user, source: str, *, change_request=None, note: str = ""):
    """Record what this block changes, one revision per object."""
    details = _user_details(user)
    if change_request is not None:
        details.update(request_details(change_request))
    if note:
        details["note"] = note
    change = _Change(source, details, _current.get())
    with transaction.atomic():
        token = _current.set(change)
        try:
            yield
        finally:
            _current.reset(token)
        for kind, object_id in change.touched:
            record(kind, object_id, source, **details)


def changes_directly(function):
    """For helpers whose first argument is the user making the change."""

    @wraps(function)
    def wrapper(user, *args, **kwargs):
        with changing(user, RevisionSource.DIRECT):
            return function(user, *args, **kwargs)

    return wrapper


def before_change(kind: str, object_id: int) -> None:
    """This object is about to change."""
    change = _current.get()
    if change is None:
        catch_up(kind, object_id)
        return
    if not change.covers((kind, object_id)):
        catch_up(kind, object_id)
    change.touched[(kind, object_id)] = True


def after_change(kind: str, object_id: int) -> None:
    """This object has changed."""
    change = _current.get()
    if change is None:
        record(kind, object_id, RevisionSource.SYSTEM)
    else:
        change.touched[(kind, object_id)] = True


# The hourly check ---------------------------------------------------------


def verify() -> tuple[list[str], dict]:
    """Recompute every chain. Returns the problems found, and each object's
    latest snapshot."""
    # Read before the revisions, so one written meanwhile isn't missing.
    heads = {
        (head.kind, head.object_id): head for head in ChangeHead.objects.all()
    }
    problems, latest, newest = [], {}, {}
    revisions = ChangeRevision.objects.order_by("kind", "object_id", "number")
    for revision in revisions.iterator(chunk_size=200):
        key = (revision.kind, revision.object_id)
        what = f"{revision.kind} {revision.object_id}"
        number, previous_hash = newest.get(key, (0, ""))
        if (revision.number, revision.previous_hash) != (
            number + 1,
            previous_hash,
        ):
            problems.append(
                f"{what}: a revision before #{revision.number} is missing"
            )
        if revision.hash != revision_hash(revision):
            problems.append(f"{what}: revision #{revision.number} was edited")
        head = heads.get(key)
        if (
            head
            and head.number == revision.number
            and head.hash != revision.hash
        ):
            problems.append(f"{what}: #{revision.number} isn't its head")
        latest[key] = revision.snapshot
        newest[key] = (revision.number, revision.hash)
    for (kind, object_id), head in heads.items():
        if newest.get((kind, object_id), (0, ""))[0] < head.number:
            problems.append(
                f"{kind} {object_id}: its newest revisions, up to "
                f"#{head.number}, were removed"
            )
    logger.info(
        "Fitting and doctrine history: %s chains, digest %s",
        len(newest),
        hashlib.sha256(
            _canonical(
                sorted([*key, *end] for key, end in newest.items())
            ).encode()
        ).hexdigest(),
    )
    return problems, latest


def record_missed(latest: dict) -> int:
    """Catch up every object whose state isn't its latest revision. Returns
    how many had been changed without being recorded."""
    missed, seen = 0, set()
    for kind, rows in OBJECTS.items():
        for row in rows():
            key = (kind, row.pk)
            seen.add(key)
            if latest.get(key) != snapshot_of(row):
                missed += catch_up(kind, row.pk)
    for (kind, object_id), snapshot in latest.items():
        if (kind, object_id) not in seen and snapshot["status"] != DELETED:
            missed += catch_up(kind, object_id)
    return missed
