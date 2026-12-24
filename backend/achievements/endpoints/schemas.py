from datetime import datetime
from typing import Literal

from ninja import Schema


class CorporationRef(Schema):
    corporation_id: int
    name: str


class PilotPosition(Schema):
    kind: Literal["strategic_fc", "tribe_chief", "group_chief"]
    name: str
    tribe: str


class DeploymentStamp(Schema):
    code: str
    name: str
    days: int
    rank: int
    pilots: int


class DeploymentRef(Schema):
    code: str
    name: str


class CampaignAwardStamp(Schema):
    code: str
    label: str
    deployment: str
    deployment_name: str


class FleetRoleStamp(Schema):
    role: str
    fleets: int
    paper: Literal["first", "standard", "bronze", "silver", "gold", "platinum"]


class WeeklyTopStamp(Schema):
    code: str
    wins: int


class PilotAchievements(Schema):
    character_id: int | None
    character_name: str
    corporation: CorporationRef | None
    since: datetime | None
    positions: list[PilotPosition]
    is_fleet_commander: bool
    deployments: list[DeploymentStamp]
    awards: list[CampaignAwardStamp]
    roles: list[FleetRoleStamp]
    weekly_tops: list[WeeklyTopStamp]
    current_deployment: DeploymentRef | None


class DeploymentPilot(Schema):
    character_id: int
    character_name: str
    rank: int
    days: int


class PilotDeploymentDetail(Schema):
    code: str
    name: str
    start: datetime
    end: datetime
    path: str
    days: int
    total_days: int
    fleets: int
    total_fleets: int
    kills: int
    rank: int
    top: list[DeploymentPilot]
