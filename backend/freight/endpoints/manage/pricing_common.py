"""Schemas for the freight pricing, system bank and station editors."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from freight.helpers.freeform import (
    fuel_per_ly,
    isotope_price,
    jump_range_ly,
)
from freight.models import (
    FreightBlockedStationType,
    FreightPricingSettings,
    FreightSystem,
)

PRICING_FIELDS = (
    "jfc_level",
    "jf_level",
    "jdc_level",
    "base_fuel_per_ly",
    "cyno_fee_millions",
    "highsec_gate_fee_millions",
    "hauler_pay_millions",
    "min_fee_millions",
    "capacity_m3",
    "charge_return_leg",
    "alliance_core_free_collateral",
    "alliance_core_collateral_modifier",
    "alliance_freeform_collateral_modifier",
    "public_collateral_modifier",
    "highsec_collateral_modifier",
    "public_max_collateral",
    "alliance_max_collateral",
    "pushx_target_discount",
)
# An empty box sends null: these caps clear to "no cap".
NULLABLE_PRICING_FIELDS = frozenset(
    {"public_max_collateral", "alliance_max_collateral"}
)


class PricingSettings(BaseModel):
    jfc_level: int
    jf_level: int
    jdc_level: int
    base_fuel_per_ly: int
    cyno_fee_millions: float
    highsec_gate_fee_millions: float
    hauler_pay_millions: float
    min_fee_millions: float
    capacity_m3: int
    charge_return_leg: bool
    alliance_core_free_collateral: int
    alliance_core_collateral_modifier: float
    alliance_freeform_collateral_modifier: float
    public_collateral_modifier: float
    highsec_collateral_modifier: float
    public_max_collateral: Optional[int] = None
    alliance_max_collateral: Optional[int] = None
    pushx_target_discount: float
    # Derived, for the editor: what the skills come to.
    fuel_per_ly: float
    jump_range_ly: float
    isotope_price: float
    updated_by: Optional[str] = None
    updated_at: Optional[datetime] = None


class PricingSettingsPatch(BaseModel):
    jfc_level: Optional[int] = Field(default=None, ge=0, le=5)
    jf_level: Optional[int] = Field(default=None, ge=0, le=5)
    jdc_level: Optional[int] = Field(default=None, ge=0, le=5)
    base_fuel_per_ly: Optional[int] = Field(default=None, ge=1)
    cyno_fee_millions: Optional[float] = Field(default=None, ge=0)
    highsec_gate_fee_millions: Optional[float] = Field(default=None, ge=0)
    hauler_pay_millions: Optional[float] = Field(default=None, ge=0)
    min_fee_millions: Optional[float] = Field(default=None, ge=0)
    capacity_m3: Optional[int] = Field(default=None, ge=1)
    charge_return_leg: Optional[bool] = None
    alliance_core_free_collateral: Optional[int] = Field(default=None, ge=0)
    alliance_core_collateral_modifier: Optional[float] = Field(
        default=None, ge=0, le=1
    )
    alliance_freeform_collateral_modifier: Optional[float] = Field(
        default=None, ge=0, le=1
    )
    public_collateral_modifier: Optional[float] = Field(
        default=None, ge=0, le=1
    )
    highsec_collateral_modifier: Optional[float] = Field(
        default=None, ge=0, le=1
    )
    public_max_collateral: Optional[int] = Field(default=None, ge=0)
    alliance_max_collateral: Optional[int] = Field(default=None, ge=0)
    pushx_target_discount: Optional[float] = Field(default=None, ge=0, le=1)


def pricing_schema(settings: FreightPricingSettings) -> PricingSettings:
    return PricingSettings(
        **{name: getattr(settings, name) for name in PRICING_FIELDS},
        fuel_per_ly=fuel_per_ly(settings),
        jump_range_ly=jump_range_ly(settings),
        isotope_price=isotope_price(),
        updated_by=(
            settings.updated_by.username if settings.updated_by else None
        ),
        updated_at=settings.updated_at,
    )


class ManageFreightSystem(BaseModel):
    solar_system_id: int
    name: str
    security: Optional[float] = None
    region_name: str
    source: str
    has_position: bool
    gate_exit_system_id: Optional[int] = None
    gate_jumps: Optional[int] = None


def manage_system_schema(system: FreightSystem) -> ManageFreightSystem:
    return ManageFreightSystem(
        solar_system_id=system.solar_system_id,
        name=system.name,
        security=system.security,
        region_name=system.region_name,
        source=system.source,
        has_position=system.has_position,
        gate_exit_system_id=system.gate_exit_system_id,
        gate_jumps=system.gate_jumps,
    )


class AddSystemsRequest(BaseModel):
    """Pasted system names: one per line, or comma separated."""

    names: list[str] = Field(min_length=1, max_length=200)


class AddSystemsResponse(BaseModel):
    added: list[ManageFreightSystem]
    already: list[ManageFreightSystem]
    unknown: list[str]


class BlockedStationType(BaseModel):
    id: int
    type_id: Optional[int] = None
    name: str
    note: str
    active: bool


def blocked_schema(row: FreightBlockedStationType) -> BlockedStationType:
    return BlockedStationType(
        id=row.id,
        type_id=row.type_id,
        name=row.name,
        note=row.note,
        active=row.active,
    )


class BlockStationTypeRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    note: str = Field(default="", max_length=128)
