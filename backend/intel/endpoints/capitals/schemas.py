from __future__ import annotations

from datetime import date, datetime

from ninja import Schema


class PilotSchema(Schema):
    character_id: int
    name: str
    corporation_name: str | None
    alliance_id: int | None
    alliance_name: str | None
    # Capital ship group ids.
    hulls: list[int]
    # "active", "inactive" or "pending".
    status: str
    last_active_month: date | None
    last_capital_at: datetime | None
    time_zone: str | None


class TargetSchema(Schema):
    alliance_id: int
    name: str
    bloc_name: str | None
    pilots: int
    active: int
    inactive: int
    pending: int
    # Capital ship group id -> how many pilots fly it.
    hulls: dict[int, int]
    time_zone: str | None
    # Still loading: the counts are not the whole picture yet.
    partial: bool
    # How far the first load has got.
    history_complete: bool
    history_cursor: date | None
    synced_on: date | None


class BlocOption(Schema):
    id: int
    name: str


class TargetListResponse(Schema):
    targets: list[TargetSchema]
    # Blocs that can be tracked whole.
    blocs: list[BlocOption]


class AddTargetRequest(Schema):
    name: str | None = None
    bloc_id: int | None = None


class AddTargetResponse(Schema):
    added: list[str]


class PilotListResponse(Schema):
    alliance_id: int
    name: str
    partial: bool
    # The day its kills were last read.
    synced_on: date | None
    pilots: list[PilotSchema]
    moved_on: list[PilotSchema]


class CheckRequest(Schema):
    text: str


class CheckResponse(Schema):
    names: int
    pilots: list[PilotSchema]
