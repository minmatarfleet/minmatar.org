"""Shared by the intel task endpoints: the gate and the serializers.

Everything a viewer is told about a structure goes through ``serialize``, so a
structure they cannot see is never named.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.db.models import Prefetch

from eveonline.helpers.characters.identity import primary_refs_for_users
from groups.helpers.feature_access import can_use_feature
from intel.models import IntelTask, IntelTaskDelivery
from intel.services.tasks import CLAIM_HOURS, can_take
from structures.models import EveStructure
from universe.access import visible_structures

FORBIDDEN = "You can't use intel tasks."
# The statuses a TaskError can carry.
TASK_ERRORS = (400, 403, 404, 409)
TIMERS_FEATURE = "structures.timers.view"


def endpoint(method: str, path: str, **spec):
    """Mark a handler with its route; the package router registers it."""

    def mark(handler):
        handler.route = (method, path, spec)
        return handler

    return mark


def user_names(user_ids) -> dict[int, tuple[int | None, str]]:
    """User id -> (main's character id, name), or the username without one."""
    ids = {pk for pk in user_ids if pk}
    refs: dict = dict(primary_refs_for_users(ids))
    missing = ids - refs.keys()
    if missing:
        for pk, username in User.objects.filter(pk__in=missing).values_list(
            "pk", "username"
        ):
            refs[pk] = (None, username)
    return refs


def tasks_query():
    return IntelTask.objects.prefetch_related(
        Prefetch(
            "deliveries",
            queryset=IntelTaskDelivery.objects.select_related(
                "timer", "report"
            ).order_by("created_at", "pk"),
        )
    )


class _Viewer:
    """What one viewer may be told about a set of tasks."""

    def __init__(self, user, tasks: list[IntelTask]):
        self.user = user
        deliveries = [d for task in tasks for d in task.deliveries.all()]
        structure_ids = {task.structure_id for task in tasks}
        structure_ids |= {d.structure_id for d in deliveries}
        structure_ids |= {d.timer.structure_id for d in deliveries if d.timer}
        structure_ids.discard(None)
        # As on the universe read fields: blank unless they work intel.
        intel = can_take(user)
        self.structures = {
            row.pk: {
                "id": row.pk,
                "name": row.name,
                "type_name": row.type_name,
                "is_target": intel and row.is_target,
                "target_note": row.target_note if intel else "",
                "condition": row.condition if intel else "",
            }
            for row in visible_structures(
                user, EveStructure.objects.filter(pk__in=structure_ids)
            )
        }
        self.names = user_names(
            [task.created_by_id for task in tasks]
            + [task.taken_by_id for task in tasks]
            + [d.user_id for d in deliveries]
        )
        self.sees_timers = any(
            d.timer for d in deliveries
        ) and can_use_feature(user, TIMERS_FEATURE)

    def name(self, user_id) -> str | None:
        ref = self.names.get(user_id)
        return ref[1] if ref else None

    def timer(self, delivery: IntelTaskDelivery) -> dict | None:
        timer = delivery.timer
        if timer is None:
            return None
        if delivery.user_id == self.user.pk:
            # As with the structure: they get their own label instead.
            named = False
        elif timer.structure_id:
            named = timer.structure_id in self.structures
        else:
            # The name is what a pilot typed; the timer board shows it.
            named = self.sees_timers
        # Its type, state and time would identify it as well as its name.
        if not named:
            return None
        return {
            "id": timer.pk,
            "name": timer.name,
            "state": timer.state,
            "type": timer.type,
            "timer": timer.timer,
        }

    def delivery(self, delivery: IntelTaskDelivery) -> dict:
        own = delivery.user_id == self.user.pk
        structure = self.structures.get(delivery.structure_id)
        # A labelled delivery is a report or timer, which may belong to a
        # row the submitter cannot see. Showing them the row or name only
        # when it is new would tell the two apart, so they get their own
        # label instead.
        if own and delivery.label:
            structure = None
        return {
            "kind": delivery.kind,
            "by": self.name(delivery.user_id),
            "at": delivery.created_at,
            "note": delivery.note,
            "label": (delivery.label or None) if own else None,
            "structure": structure,
            "report_id": (
                delivery.report.public_id if delivery.report else None
            ),
            "timer": self.timer(delivery),
        }

    def claim_lapses_at(self, task: IntelTask) -> datetime | None:
        if task.status != IntelTask.Status.TAKEN:
            return None
        newest = max(
            [task.taken_at] + [d.created_at for d in task.deliveries.all()]
        )
        # The task's own end closes the claim too.
        return min(newest + timedelta(hours=CLAIM_HOURS), task.expires_at)

    def task(self, task: IntelTask) -> dict:
        structure = self.structures.get(task.structure_id)
        return {
            "id": task.pk,
            "kind": task.kind,
            "system_id": task.solar_system_id,
            "system_name": task.system_name,
            "structure": structure,
            "hidden_structure": bool(task.structure_id) and structure is None,
            "instructions": task.instructions,
            "urgency": task.urgency,
            "status": task.status,
            "created_by": self.name(task.created_by_id),
            "taken_by": self.name(task.taken_by_id),
            "taken_by_me": task.taken_by_id == self.user.pk,
            "created_at": task.created_at,
            "expires_at": task.expires_at,
            "claim_lapses_at": self.claim_lapses_at(task),
            "deliveries": [self.delivery(d) for d in task.deliveries.all()],
        }


def serialize(user, tasks) -> list[dict]:
    """Tasks from ``tasks_query()`` as ``user`` may see them."""
    tasks = list(tasks)
    viewer = _Viewer(user, tasks)
    return [viewer.task(task) for task in tasks]


def serialize_one(user, task_id: int) -> dict:
    return serialize(user, tasks_query().filter(pk=task_id))[0]
