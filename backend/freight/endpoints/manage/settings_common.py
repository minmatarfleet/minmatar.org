"""Schemas for the freight service settings and the change log."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from freight.models import FreightChangeLog, FreightSettings

SETTINGS_FIELDS = (
    "corporation_id",
    "default_max_m3",
    "default_max_collateral",
    "default_expiration_days",
    "default_days_to_complete",
    "quote_disclaimer",
)
# An empty box sends null; only the caps clear.
NULLABLE_SETTINGS_FIELDS = frozenset(
    {"default_max_m3", "default_max_collateral"}
)


def can_edit_corporation(user) -> bool:
    """The contract corporation is a superuser's to change (owner decision)."""
    return bool(
        user
        and getattr(user, "is_active", False)
        and getattr(user, "is_superuser", False)
    )


class FreightServiceSettings(BaseModel):
    corporation_id: int
    default_max_m3: Optional[int] = None
    default_max_collateral: Optional[int] = None
    default_expiration_days: int
    default_days_to_complete: int
    quote_disclaimer: str
    updated_at: datetime
    updated_by_name: str = ""
    # Only superusers change the contract corporation; chiefs see it read-only.
    can_edit_corporation: bool = False


MAX_INT = 2_147_483_647
MAX_BIGINT = 9_223_372_036_854_775_807


class FreightServiceSettingsPatch(BaseModel):
    # Upper bounds are the columns' own: a larger number is a 422 here, not
    # a database error.
    corporation_id: Optional[int] = Field(default=None, ge=1, le=MAX_BIGINT)
    default_max_m3: Optional[int] = Field(default=None, ge=0, le=MAX_INT)
    default_max_collateral: Optional[int] = Field(
        default=None, ge=0, le=MAX_BIGINT
    )
    default_expiration_days: Optional[int] = Field(default=None, ge=1, le=365)
    default_days_to_complete: Optional[int] = Field(default=None, ge=1, le=365)
    quote_disclaimer: Optional[str] = Field(
        default=None, max_length=FreightSettings.DISCLAIMER_MAX_LENGTH
    )


class FreightChangeLogEntry(BaseModel):
    id: int
    created_at: datetime
    user_name: str
    target: str
    target_id: Optional[int] = None
    target_label: str
    action: str
    field: str
    old_value: str
    new_value: str


class FreightChangeLogPage(BaseModel):
    entries: list[FreightChangeLogEntry]
    total: int


def settings_schema(
    settings: FreightSettings,
    names: Optional[dict] = None,
    user=None,
) -> FreightServiceSettings:
    return FreightServiceSettings(
        corporation_id=settings.corporation_id,
        default_max_m3=settings.default_max_m3,
        default_max_collateral=settings.default_max_collateral,
        default_expiration_days=settings.default_expiration_days,
        default_days_to_complete=settings.default_days_to_complete,
        quote_disclaimer=settings.quote_disclaimer,
        updated_at=settings.updated_at,
        updated_by_name=(names or {}).get(settings.updated_by_id, ""),
        can_edit_corporation=can_edit_corporation(user),
    )


def change_log_entry(
    row: FreightChangeLog, names: dict
) -> FreightChangeLogEntry:
    return FreightChangeLogEntry(
        id=row.pk,
        created_at=row.created_at,
        user_name=names.get(row.user_id, ""),
        target=row.target,
        target_id=row.target_id,
        target_label=row.target_label,
        action=row.action,
        field=row.field,
        old_value=row.old_value,
        new_value=row.new_value,
    )
