"""Rules for intel tasks: who may create, take and deliver, and when a claim
or a task runs out.

Endpoints turn a ``TaskError`` into its status and message.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Sequence
from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from discord.outbox import on_commit_enqueue
from groups.helpers.feature_access import can_use_feature
from intel.helpers.task_posts import alert_group
from intel.models import IntelTask, IntelTaskDelivery, IntelTaskPost
from intel.services.fixtures import constellation_systems
from intel.services.systems import resolve_system
from structures.models import EveStructure
from universe.access import can_see_structure

logger = logging.getLogger(__name__)

CLAIM_HOURS = 24
TASK_DAYS = 7

TAKE_FEATURE = "intel.tasks"
# Fleet commanders. Strategic FCs may too.
MANAGE_FEATURE = "intel.tasks.manage"
STRATEGIC_FEATURE = "fleets.manage_any"

MAX_TEXT = 500
# A sender silent for this long has died. Longer than Discord's 429 backoff.
SEND_CLAIM = timedelta(minutes=5)
LIVE = (IntelTask.Status.OPEN, IntelTask.Status.TAKEN)


class TaskError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


MAX_SYSTEMS = 50


def can_manage(user) -> bool:
    return can_use_feature(user, MANAGE_FEATURE) or can_use_feature(
        user, STRATEGIC_FEATURE
    )


def can_take(user) -> bool:
    return can_use_feature(user, TAKE_FEATURE) or can_manage(user)


def create_tasks(
    user,
    *,
    kind: str,
    system_names: Sequence[str] = (),
    constellation: str = "",
    structure_id: int | None = None,
    instructions: str = "",
    urgency: str = IntelTask.Urgency.NORMAL,
) -> list[IntelTask]:
    """One task per system (or one for a structure), sharing a batch.

    A ``constellation`` replaces ``system_names`` with its systems.
    """
    if not can_manage(user):
        raise TaskError(403, "You can't create intel tasks.")
    if kind not in IntelTask.Kind.values:
        raise TaskError(400, "Pick what kind of task this is.")
    if urgency not in IntelTask.Urgency.values:
        raise TaskError(400, "Pick how urgent this is.")
    instructions = (instructions or "").strip()
    if len(instructions) > MAX_TEXT:
        raise TaskError(400, f"Keep instructions to {MAX_TEXT} characters.")

    if len(system_names) > MAX_SYSTEMS:
        raise TaskError(400, f"Name up to {MAX_SYSTEMS} systems.")

    constellation = (constellation or "").strip()
    structure = None
    if kind == IntelTask.Kind.CHECK_STRUCTURE:
        if system_names or constellation:
            raise TaskError(400, "The structure already names the system.")
        structure = _visible_structure(user, structure_id)
        systems = [(structure.system_id, structure.system_name)]
    else:
        if structure_id is not None:
            raise TaskError(400, "Only a structure check takes a structure.")
        if constellation:
            system_names = constellation_systems(constellation)
            if not system_names:
                raise TaskError(400, "We don't know that constellation.")
        systems = _systems(system_names)

    batch = secrets.token_hex(8)
    expires_at = timezone.now() + timedelta(days=TASK_DAYS)
    with transaction.atomic():
        created = [
            IntelTask.objects.create(
                kind=kind,
                solar_system_id=system_id,
                system_name=system_name,
                structure=structure,
                instructions=instructions,
                urgency=urgency,
                batch=batch,
                created_by=user,
                expires_at=expires_at,
            )
            for system_id, system_name in systems
        ]
        group = alert_group()
        if group:
            IntelTaskPost.objects.create(
                batch=batch, channel_id=group.effective_discord_channel_id
            )
            _queue_post_sync(batch)
    return created


def _queue_post_sync(batch: str) -> None:
    # pylint: disable-next=import-outside-toplevel
    from intel.tasks import sync_intel_task_post  # it imports this module

    on_commit_enqueue(sync_intel_task_post, (batch,), f"intel tasks {batch}")


def _status_changed(batches) -> None:
    """Bring the Discord message of each batch that has one up to date."""
    posted = IntelTaskPost.objects.filter(batch__in=batches)
    for batch in posted.values_list("batch", flat=True):
        _queue_post_sync(batch)


def _visible_structure(user, structure_id: int | None) -> EveStructure:
    # Missing and hidden get the same answer, so an id can't be probed.
    structure = EveStructure.objects.filter(pk=structure_id).first()
    if structure is None or not can_see_structure(user, structure):
        raise TaskError(400, "Pick a structure.")
    return structure


def _systems(names: Sequence[str]) -> list[tuple[int, str]]:
    systems = {}
    for name in names:
        system = resolve_system(name)
        if system is None:
            raise TaskError(400, f'We don\'t know the system "{name}".')
        systems[system[0]] = system
    if not systems:
        raise TaskError(400, "Pick at least one system.")
    return list(systems.values())


def _locked(task_id: int) -> IntelTask:
    task = IntelTask.objects.select_for_update().filter(pk=task_id).first()
    if task is None:
        raise TaskError(404, "No such task.")
    return task


def _own_claim(user, task_id: int) -> IntelTask:
    """The locked task, which ``user`` must be the one working on."""
    if not can_take(user):
        raise TaskError(403, "You can't work on intel tasks.")
    task = _locked(task_id)
    if task.status != IntelTask.Status.TAKEN:
        raise TaskError(409, "This task isn't taken.")
    if task.taken_by_id != user.pk:
        raise TaskError(403, "Someone else took this.")
    return task


def _live_claim(user, task_id: int) -> IntelTask:
    """The caller's claim, refused once it has run out.

    ``lapse`` only sweeps now and then, so check the same limits here.
    """
    task = _own_claim(user, task_id)
    now = timezone.now()
    if task.expires_at <= now:
        raise TaskError(409, "This task is closed.")
    cutoff = now - timedelta(hours=CLAIM_HOURS)
    if (
        task.taken_at <= cutoff
        and not task.deliveries.filter(created_at__gt=cutoff).exists()
    ):
        raise TaskError(409, "Your claim on this task has lapsed.")
    return task


@transaction.atomic
def take(user, task_id: int) -> IntelTask:
    if not can_take(user):
        raise TaskError(403, "You can't take intel tasks.")
    task = _locked(task_id)
    now = timezone.now()
    if task.status == IntelTask.Status.TAKEN:
        raise TaskError(409, "Someone already took this.")
    if task.status != IntelTask.Status.OPEN or task.expires_at <= now:
        raise TaskError(409, "This task is closed.")
    task.status = IntelTask.Status.TAKEN
    task.taken_by = user
    task.taken_at = now
    task.save(update_fields=["status", "taken_by", "taken_at"])
    _status_changed([task.batch])
    return task


@transaction.atomic
def hand_back(user, task_id: int) -> IntelTask:
    task = _own_claim(user, task_id)
    task.status = IntelTask.Status.OPEN
    task.taken_by = None
    task.taken_at = None
    task.save(update_fields=["status", "taken_by", "taken_at"])
    _status_changed([task.batch])
    return task


@transaction.atomic
def finish(user, task_id: int) -> IntelTask:
    task = _live_claim(user, task_id)
    if not task.deliveries.filter(user=user).exists():
        raise TaskError(
            400, 'Deliver something first. "Found nothing" is a note.'
        )
    task.status = IntelTask.Status.DONE
    task.done_at = timezone.now()
    task.save(update_fields=["status", "done_at"])
    _status_changed([task.batch])
    return task


@transaction.atomic
def cancel(user, task_id: int) -> IntelTask:
    if not can_manage(user):
        raise TaskError(403, "You can't cancel intel tasks.")
    task = _locked(task_id)
    if task.status not in LIVE:
        raise TaskError(409, "This task is closed.")
    task.status = IntelTask.Status.CANCELLED
    task.save(update_fields=["status"])
    _status_changed([task.batch])
    return task


@transaction.atomic
def add_note(user, task_id: int, note: str) -> IntelTaskDelivery:
    task = _live_claim(user, task_id)
    note = (note or "").strip()
    if not note or len(note) > MAX_TEXT:
        raise TaskError(400, f"Write a note of up to {MAX_TEXT} characters.")
    return task.deliveries.create(
        user=user, kind=IntelTaskDelivery.Kind.NOTE, note=note
    )


@transaction.atomic
def claimed_task(user, task_id: int | None) -> IntelTask | None:
    """The task ``user`` has taken and may still deliver to, or None."""
    if task_id is None:
        return None
    try:
        return _live_claim(user, task_id)
    except TaskError:
        return None


def _fits(user, task: IntelTask, structure: EveStructure) -> bool:
    """Whether a structure delivery answers the task.

    Whether a link happens is told to the submitter, so it may not depend
    on a structure they can't see: a check of a hidden structure takes none,
    and a scan only compares the system, which they named or can see.
    """
    if task.kind == IntelTask.Kind.CHECK_STRUCTURE:
        return structure.pk == task.structure_id and can_see_structure(
            user, structure
        )
    if task.kind == IntelTask.Kind.SCAN_SYSTEM:
        return structure.system_id == task.solar_system_id
    return True


def delivery_label(system: str, type_name: str, name: str | None) -> str:
    """A delivery's label, only ever from what the submitter sent."""
    parts = (system, type_name, name)
    return " ".join(" ".join((part or "") for part in parts).split())


def link_delivery(
    user,
    task_id: int | None,
    *,
    structure=None,
    timer=None,
    report=None,
    label: str = "",
) -> IntelTaskDelivery | None:
    """Link a saved structure, timer or report to the caller's taken task.
    A structure must also fit the task.

    The record is already saved, so this never fails the caller: a task that
    is not theirs (any more), or a link that breaks, gives None. Pass one
    record.
    """
    if task_id is None:
        return None
    try:
        return _link(user, task_id, structure, timer, report, label)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("Could not link a delivery to intel task %s", task_id)
        return None


@transaction.atomic
def _link(
    user, task_id, structure, timer, report, label
) -> IntelTaskDelivery | None:
    if structure is not None:
        kind = IntelTaskDelivery.Kind.STRUCTURE
    elif timer is not None:
        kind = IntelTaskDelivery.Kind.TIMER
    elif report is not None:
        kind = IntelTaskDelivery.Kind.REPORT
    else:
        return None
    task = claimed_task(user, task_id)
    if task is None:
        return None
    if structure is not None and not _fits(user, task, structure):
        return None
    if timer is not None:
        # Sent twice, the timer is still one delivery.
        earlier = task.deliveries.filter(user=user, timer=timer).first()
        if earlier:
            return earlier
    return task.deliveries.create(
        user=user,
        kind=kind,
        structure=structure,
        timer=timer,
        report=report,
        label=label[:255],
    )


@transaction.atomic
def lapse(now: datetime | None = None) -> dict[str, list[int]]:
    """Expire old tasks, then reopen claims with nothing new for a day.

    The day runs from the take or the newest delivery, whichever is later.
    """
    now = now or timezone.now()
    cutoff = now - timedelta(hours=CLAIM_HOURS)

    expired = _locked_ids(
        IntelTask.objects.filter(status__in=LIVE, expires_at__lte=now)
    )
    IntelTask.objects.filter(pk__in=expired).update(
        status=IntelTask.Status.EXPIRED
    )

    stale = _locked_ids(
        IntelTask.objects.filter(
            status=IntelTask.Status.TAKEN, taken_at__lte=cutoff
        )
    )
    # Read after the locks, so a delivery made while we waited counts.
    active = set(
        IntelTaskDelivery.objects.filter(
            task_id__in=stale, created_at__gt=cutoff
        ).values_list("task_id", flat=True)
    )
    released = [pk for pk in stale if pk not in active]
    IntelTask.objects.filter(pk__in=released).update(
        status=IntelTask.Status.OPEN, taken_by=None, taken_at=None
    )
    changed = IntelTask.objects.filter(pk__in=released + expired).values(
        "batch"
    )
    _status_changed(changed)
    _retry_first_posts(skip=changed)
    return {"released": released, "expired": expired}


def _retry_first_posts(skip) -> None:
    """Queue the batches with an open task whose first post never went out,
    and the posts whose sender died.

    The sync claims the post, so a batch still gets one message.
    """
    unposted = Q(
        message_id__isnull=True,
        batch__in=IntelTask.objects.filter(
            status=IntelTask.Status.OPEN
        ).values("batch"),
    )
    abandoned = Q(sending_at__lte=timezone.now() - SEND_CLAIM)
    stuck = IntelTaskPost.objects.filter(
        unposted | abandoned, gone=False
    ).exclude(batch__in=skip)
    for batch in stuck.values_list("batch", flat=True):
        _queue_post_sync(batch)


def _locked_ids(queryset) -> list[int]:
    return list(
        queryset.select_for_update()
        .order_by("pk")
        .values_list("pk", flat=True)
    )
