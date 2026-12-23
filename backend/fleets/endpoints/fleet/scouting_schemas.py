"""What the fleet scouting endpoints take and answer."""

from datetime import datetime
from typing import List, Literal

from pydantic import BaseModel, Field

from app.limits import MAX_PASTE_CHARS


class ScoutReason(BaseModel):
    """The timer or target in a system; empty for a viewer who may not
    see it."""

    type_id: int | None = None
    type_name: str = ""
    timer_state: str = ""
    timer_at: datetime | None = None


class ScoutOption(ScoutReason):
    key: str
    name: str
    # Set for a group.
    alliance_id: int | None = None
    form_up: bool = False


class ScoutPilot(BaseModel):
    character_id: int
    character_name: str


class ScoutGroup(BaseModel):
    kind: Literal["alliance", "corporation"]
    id: int
    name: str
    count: int


class ScoutReport(BaseModel):
    id: int
    created_at: datetime
    scout: ScoutPilot | None = None
    system_name: str
    note: str
    pilots: int
    # False when ESI couldn't say who the pilots are.
    resolved: bool
    hostile: int
    neutral: int
    friendly: int
    # The hostile ones, biggest first.
    groups: List[ScoutGroup]


class ScoutCount(BaseModel):
    at: datetime
    count: int


class ScoutSystem(ScoutCount):
    system_name: str


class ScoutRequest(ScoutReason):
    id: int
    name: str
    # Set when a group is watched, null for a location.
    alliance_id: int | None = None
    scout: ScoutPilot | None = None
    taken: bool
    mine: bool
    # The newest one.
    report: ScoutReport | None = None
    # Where a watched group is now, most pilots first.
    systems: List[ScoutSystem]
    history: List[ScoutCount]


class FleetScoutingResponse(BaseModel):
    fleet_id: int
    can_ask: bool
    can_scout: bool
    over: bool
    # Why Recon gets no Discord post, for the FC; "" when it does.
    silence: Literal["", "hidden", "no_channel"]
    requests: List[ScoutRequest]
    locations: List[ScoutOption]
    groups: List[ScoutOption]


class FleetScoutingAskRequest(BaseModel):
    # ScoutOption.key of each one picked.
    keys: List[str] = Field(default_factory=list, max_length=20)
    # Any other system or alliance, by name; several with commas.
    other: str = Field(default="", max_length=500)
    ping: bool = False


class FleetScoutingReportRequest(BaseModel):
    local: str = Field(default="", max_length=MAX_PASTE_CHARS)
    # Where a watched group is.
    system: str = Field(default="", max_length=255)
    note: str = Field(default="", max_length=500)
    # Nobody there, or no sign of the group.
    nobody: bool = False


class ScoutedPilot(BaseModel):
    id: int | None = None
    name: str
    # Their alliance, or corporation without one.
    group: str = ""
    standing: Literal["hostile", "neutral", "friendly"] | None = None


class FleetScoutedPilotsResponse(BaseModel):
    name: str
    created_at: datetime
    pilots: List[ScoutedPilot]
