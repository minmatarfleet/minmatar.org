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
    FreightServiceCorporation,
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
    "capacity_m3",
    "charge_return_leg",
    "corporation_free_collateral",
    "corporation_collateral_modifier",
    "standard_collateral_modifier",
    "highsec_collateral_modifier",
    "standard_max_collateral",
    "express_fee_millions",
    "express_expiration_days",
    "express_days_to_complete",
    "show_savings",
    "pushx_base_millions",
    "pushx_per_system_millions",
    "pushx_express_millions",
    "blackfrog_express_millions",
    "blackfrog_1jump_1b_millions",
    "blackfrog_1jump_4b_millions",
    "blackfrog_1jump_10b_millions",
    "blackfrog_2jump_1b_millions",
    "blackfrog_2jump_4b_millions",
    "blackfrog_2jump_10b_millions",
    "blackfrog_max_m3",
)
# An empty box sends null: these caps clear to "no cap".
NULLABLE_PRICING_FIELDS = frozenset({"standard_max_collateral"})


class PricingSettings(BaseModel):
    jfc_level: int
    jf_level: int
    jdc_level: int
    base_fuel_per_ly: int
    cyno_fee_millions: float
    highsec_gate_fee_millions: float
    hauler_pay_millions: float
    capacity_m3: int
    charge_return_leg: bool
    corporation_free_collateral: int
    corporation_collateral_modifier: float
    standard_collateral_modifier: float
    highsec_collateral_modifier: float
    standard_max_collateral: Optional[int] = None
    express_fee_millions: float
    express_expiration_days: int
    express_days_to_complete: int
    show_savings: bool = True
    pushx_base_millions: float = 200
    pushx_per_system_millions: float = 100
    pushx_express_millions: float = 200
    blackfrog_express_millions: float = 0
    blackfrog_1jump_1b_millions: float = 250
    blackfrog_1jump_4b_millions: float = 325
    blackfrog_1jump_10b_millions: float = 450
    blackfrog_2jump_1b_millions: float = 375
    blackfrog_2jump_4b_millions: float = 450
    blackfrog_2jump_10b_millions: float = 575
    blackfrog_max_m3: int = 340_000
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
    capacity_m3: Optional[int] = Field(default=None, ge=1)
    charge_return_leg: Optional[bool] = None
    corporation_free_collateral: Optional[int] = Field(default=None, ge=0)
    corporation_collateral_modifier: Optional[float] = Field(
        default=None, ge=0, le=1
    )
    standard_collateral_modifier: Optional[float] = Field(
        default=None, ge=0, le=1
    )
    highsec_collateral_modifier: Optional[float] = Field(
        default=None, ge=0, le=1
    )
    standard_max_collateral: Optional[int] = Field(default=None, ge=0)
    express_fee_millions: Optional[float] = Field(default=None, ge=0)
    express_expiration_days: Optional[int] = Field(default=None, ge=1)
    express_days_to_complete: Optional[int] = Field(default=None, ge=1)
    show_savings: Optional[bool] = None
    pushx_base_millions: Optional[float] = Field(default=None, ge=0)
    pushx_per_system_millions: Optional[float] = Field(default=None, ge=0)
    pushx_express_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_express_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_1jump_1b_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_1jump_4b_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_1jump_10b_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_2jump_1b_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_2jump_4b_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_2jump_10b_millions: Optional[float] = Field(default=None, ge=0)
    blackfrog_max_m3: Optional[int] = Field(default=None, ge=1)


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


class ServiceCorporation(BaseModel):
    corporation_id: int
    name: str
    ticker: str


def service_corporation_schema(
    row: FreightServiceCorporation,
) -> ServiceCorporation:
    return ServiceCorporation(
        corporation_id=row.corporation_id, name=row.name, ticker=row.ticker
    )


class AddServiceCorporationRequest(BaseModel):
    """A corporation's name or ticker."""

    name: str = Field(min_length=1, max_length=255)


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
    # NPC stations of this model we know of: what blocking it drops.
    station_count: int = 0


def blocked_schema(
    row: FreightBlockedStationType, station_count: int = 0
) -> BlockedStationType:
    return BlockedStationType(
        id=row.id,
        type_id=row.type_id,
        name=row.name,
        note=row.note,
        active=row.active,
        station_count=station_count,
    )


class PricingPreviewLeg(BaseModel):
    from_system_name: str
    to_system_name: str
    ly: float


class PricingPreview(BaseModel):
    """A freeform quote between two bank systems at the saved settings,
    laid out as checkout's summary lines."""

    origin_system_id: int
    origin_system_name: str
    destination_system_id: int
    destination_system_name: str
    collateral: int
    fuel: int
    fuel_out: int
    fuel_back: int
    out_ly: float
    return_ly: float
    midpoints: int
    cynos: int
    highsec: int
    legs: list[PricingPreviewLeg]
    cargo: int
    collateral_fee: int
    reward: int


class BlockStationTypeRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    note: str = Field(default="", max_length=128)
