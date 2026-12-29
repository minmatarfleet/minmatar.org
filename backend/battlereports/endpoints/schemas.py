"""Request and response shapes for /api/brs."""

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from fleets.endpoints.fleet.get_fleet_fight_report import (
    FleetBattleActivity,
    FleetBattleGroup,
    FleetBattleKillmail,
    FleetBattlePilot,
    FleetBattleSystem,
    FleetBattleTotals,
)


class BattleReportFightIn(BaseModel):
    systems: List[int]
    start: datetime
    end: datetime


class BattleReportCreateRequest(BaseModel):
    title: str = Field("", max_length=120)
    description: str = Field("", max_length=2000)
    visibility: str = "public"
    fights: List[BattleReportFightIn] = []
    # A zKillboard related link or a br.evetools report link.
    url: str = ""
    # Killmail ids or links, one or more a line.
    killmails: str = ""


class BattleReportSideIn(BaseModel):
    name: str = ""
    # Alliance ids, or corporation ids for groups with no alliance.
    groups: List[int] = []


class BattleReportMoveIn(BaseModel):
    # An alliance id, or a corporation id for a group with no alliance.
    group: int
    # The side it moves to, by index.
    side: int


class BattleReportPatchRequest(BaseModel):
    title: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = Field(None, max_length=2000)
    visibility: Optional[str] = None
    sides: Optional[List[BattleReportSideIn]] = None
    # Drop the saved sides and go back to the automatic split.
    reset_sides: bool = False
    # Move one group to another side, keeping every other group where it
    # is (the report's « » buttons).
    move: Optional[BattleReportMoveIn] = None


class BattleReportFight(BaseModel):
    systems: List[FleetBattleSystem]
    start: datetime
    end: datetime


class BattleReportListItem(BaseModel):
    slug: str
    title: str
    status: str
    visibility: str
    killmail_count: int
    isk_destroyed: int
    started_at: Optional[datetime] = None
    systems: List[FleetBattleSystem]
    created_by_name: str
    created_at: datetime
    can_manage: bool


class BattleReportSide(BaseModel):
    index: int
    name: str
    # Holds our alliance's pilots.
    ours: bool
    # Our side, the side that fought it the most, or any other; every side
    # is "other" when we weren't there. The report's colors go by this.
    stance: Literal["us", "them", "other"]
    totals: FleetBattleTotals
    groups: List[FleetBattleGroup]
    pilots: List[FleetBattlePilot]


class BattleReportResponse(BaseModel):
    slug: str
    title: str
    description: str
    visibility: str
    status: str
    # Why the last build failed, for the pilot.
    error: str
    # zKillboard stopped answering part way through the last build.
    incomplete: bool
    created_by_name: str
    created_at: datetime
    built_at: Optional[datetime] = None
    can_manage: bool
    # The fights the report was asked to cover; empty for links and ids.
    fights: List[BattleReportFight]
    url: str
    killmail_ids: int
    # The first and last mail.
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    minutes: int
    pilots: int
    isk_destroyed: int
    systems: List[FleetBattleSystem]
    # True when the creator set the sides; false for the automatic split.
    custom_sides: bool
    sides: List[BattleReportSide]
    killmails: List[FleetBattleKillmail]
    # ISK lost each minute, one number per side.
    activity: List[FleetBattleActivity]
    # zKillboard's related page for the first system, at the busiest hour.
    zkill_url: str
    # The same fight on br.evetools: the report the creator linked, else
    # its related page for the busiest system and hour.
    brtools_url: str = ""
    # The region all the systems are in, or "" when they span regions.
    region: str = ""
