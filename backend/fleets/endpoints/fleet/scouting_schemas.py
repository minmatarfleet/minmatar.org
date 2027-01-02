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
    # Its capital pilots, not everyone.
    count_capitals: bool = False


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
    # The fleet it was counted for, when that can be another one.
    fleet_id: int | None = None


class ScoutSystem(ScoutCount):
    system_name: str


class ScoutHulls(BaseModel):
    # A capital ship group, as in PilotSchema.hulls.
    group_id: int
    count: int


class ScoutCapitals(ScoutSystem):
    """A group's capital pilots on one fleet; ``system_name`` is empty when
    there was no sign of them."""

    fleet_id: int
    fleet_name: str
    # How many the group had active then.
    active: int | None = None
    # The classes they were seen flying. One pilot can fly several.
    hulls: List[ScoutHulls]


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
    # Set when only the group's capital pilots are counted: ``history`` is
    # then one count a fleet.
    count_capitals: bool = False
    # This fleet's count, or the last one of an earlier fleet.
    capitals: ScoutCapitals | None = None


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
    capital_groups: List[ScoutOption]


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
    # Where capitals were counted, the ship groups they fly.
    hulls: List[int] = Field(default_factory=list)


class FleetScoutedPilotsResponse(BaseModel):
    name: str
    created_at: datetime
    count_capitals: bool = False
    pilots: List[ScoutedPilot]
