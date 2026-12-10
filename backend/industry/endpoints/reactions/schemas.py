"""Schemas for the reactions tracker endpoint."""

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel

ReactionMode = Literal["sell", "instant"]
ReactionGroup = Literal[
    "intermediate",
    "composite",
    "booster",
    "polymer",
    "neurolink",
    "mineral",
    "other",
]
ReactionDepth = Literal["deep", "medium", "shallow", "thin"]
ReactionSection = Literal["steady", "swings", "thin", "losing"]


class ReactionRefineryResponse(BaseModel):
    """One alliance refinery and what its slot plan makes today."""

    location_id: int
    name: str
    solar_system_name: str
    structure: str
    # System reaction cost index (0.075 = 7.5%), before CCP's 4%.
    cost_index: float
    system_cost_bonus: float
    facility_tax: float
    isk_per_day: float
    typical_isk_per_day: float
    generated_at: datetime


class ReactionSwingResponse(BaseModel):
    """Net per slot-day over the last 90 days of Jita history."""

    profit_days: int
    days: int
    p10: float
    median: float
    p90: float


class ReactionRowResponse(BaseModel):
    """One reaction formula at the selected refinery."""

    type_id: int
    name: str
    group: ReactionGroup
    section: Optional[ReactionSection]
    depth: ReactionDepth
    steady: bool
    # Slots of this reaction Jita buys each day.
    market_slots_per_day: float
    # Net per slot-day today, for the requested mode.
    today: float
    net_per_slot_day: float
    net_per_slot_day_instant: float
    input_capital_per_slot: float
    input_cost_per_run: float
    job_fee_per_run: float
    runs_per_day_per_slot: float
    market_runs_per_day: float
    jita_sell: float
    jita_buy: float
    swing: Optional[ReactionSwingResponse]
    plan_slots: Optional[float]


class ReactionPlanSlotResponse(BaseModel):
    type_id: int
    name: str
    slots: float
    isk_per_day: float


class ReactionPlanResponse(BaseModel):
    """One character's 11 slots at the selected refinery."""

    slots_total: int
    slots_used: float
    isk_per_day: float
    typical_isk_per_day: float
    input_capital: float
    slots: List[ReactionPlanSlotResponse]


class ReactionsResponse(BaseModel):
    """Every reaction priced at the selected refinery, plus every refinery's plan."""

    mode: ReactionMode
    generated_at: Optional[datetime]
    history_to: Optional[date]
    refinery_id: Optional[int]
    refineries: List[ReactionRefineryResponse]
    plan: Optional[ReactionPlanResponse]
    rows: List[ReactionRowResponse]
