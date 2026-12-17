"""Request and response shapes of the intel task API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from ninja import Schema


class TaskStructureSchema(Schema):
    id: int
    name: str
    type_name: str
    # The hitlist and what scouts saw, as on Universe > Structures.
    is_target: bool
    target_note: str
    condition: Literal["", "reinforced", "low_power", "abandoned"]


class TaskTimerSchema(Schema):
    id: int
    name: str
    state: str
    type: str
    timer: datetime


class TaskDeliverySchema(Schema):
    kind: str
    by: str | None
    at: datetime
    note: str
    # Only for the pilot who delivered it.
    label: str | None
    structure: TaskStructureSchema | None
    report_id: str | None
    # None also when the viewer may not be told about the timer.
    timer: TaskTimerSchema | None


class TaskSchema(Schema):
    id: int
    kind: str
    system_id: int
    system_name: str
    structure: TaskStructureSchema | None
    # The task is about a structure the viewer cannot see.
    hidden_structure: bool
    instructions: str
    urgency: str
    status: str
    created_by: str | None
    taken_by: str | None
    taken_by_me: bool
    created_at: datetime
    expires_at: datetime
    # Taken tasks only: when the claim ends unless something is delivered.
    claim_lapses_at: datetime | None = None
    deliveries: list[TaskDeliverySchema]


class TaskListResponse(Schema):
    open: list[TaskSchema]
    done: list[TaskSchema]
    can_manage: bool
    can_take: bool


class CreateTasksRequest(Schema):
    kind: str
    system_names: list[str] = []
    constellation: str = ""
    structure_id: int | None = None
    instructions: str = ""
    urgency: str = "normal"


class CreateTasksResponse(Schema):
    tasks: list[TaskSchema]
    posted_to_discord: bool


class TaskNoteRequest(Schema):
    note: str


class ScoutActivitySchema(Schema):
    name: str
    character_id: int | None
    done: int


class TaskActivityResponse(Schema):
    month: str
    scouts: list[ScoutActivitySchema]
