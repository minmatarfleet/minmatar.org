"""Shared schemas and checks for the LP price Settings endpoints.

Access is the ``industry.loyalty.settings`` feature (legacy permission
``industry.change_industryloyaltypoint``). Price history is read-only. LP
corps, accounts and contacts are edited in the Django admin.
"""

from typing import Optional

from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from groups.helpers.feature_access import can_use_feature
from industry.endpoints.loyalty.schemas import LoyaltyVolumeDiscount
from industry.models import IndustryLoyaltyPoint

FEATURE = "industry.loyalty.settings"
MAX_DISCOUNTS = 10


def can_edit_settings(user) -> bool:
    return can_use_feature(user, FEATURE)


def forbidden():
    return 403, ErrorResponse.new("LP settings permission required")


class SettingsCurrency(BaseModel):
    id: int
    name: str
    corporation_id: int
    # What we pay per LP.
    default_isk_per_lp: int
    # What buyers pay us; null when we don't sell this LP.
    sell_isk_per_lp: Optional[int]
    volume_discounts: list[LoyaltyVolumeDiscount]
    conversion_fee_percent: int
    purchase_contract_to: str
    allow_buy: bool
    allow_sell: bool


class SettingsVolumeDiscount(BaseModel):
    from_lp: int = Field(gt=0, le=10**9)
    isk_per_lp: int = Field(gt=0, le=10**6)


class CurrencyPatchRequest(BaseModel):
    """Only what is sent changes; ``volume_discounts`` replaces them all."""

    default_isk_per_lp: Optional[int] = Field(default=None, ge=0, le=10**6)
    sell_isk_per_lp: Optional[int] = Field(default=None, gt=0, le=10**6)
    volume_discounts: Optional[list[SettingsVolumeDiscount]] = Field(
        default=None, max_length=MAX_DISCOUNTS
    )
    conversion_fee_percent: Optional[int] = Field(default=None, ge=0, le=100)
    purchase_contract_to: Optional[str] = Field(default=None, max_length=128)
    allow_buy: Optional[bool] = None
    allow_sell: Optional[bool] = None


def currency_schema(currency: IndustryLoyaltyPoint) -> SettingsCurrency:
    return SettingsCurrency(
        id=currency.id,
        name=currency.name,
        corporation_id=currency.corporation_id,
        default_isk_per_lp=currency.default_isk_per_lp,
        sell_isk_per_lp=currency.sell_isk_per_lp,
        volume_discounts=[
            LoyaltyVolumeDiscount(
                from_lp=discount.from_lp, isk_per_lp=discount.isk_per_lp
            )
            for discount in currency.volume_discounts.all()
        ],
        conversion_fee_percent=currency.conversion_fee_percent,
        purchase_contract_to=currency.purchase_contract_to,
        allow_buy=currency.allow_buy,
        allow_sell=currency.allow_sell,
    )
