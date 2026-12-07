"""Shared schemas and rows for the discount code editor."""

from datetime import date, datetime
from typing import Optional

from django.db.models import Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone
from pydantic import BaseModel, Field

from eveonline.models import EvePlayer
from freight.endpoints.schemas import FreightContractResponse
from freight.helpers.discounts import eve_date
from freight.models import (
    FreightContractCheck,
    FreightDiscountCode,
    FreightDiscountQuote,
)

ACTIVE = "active"
OFF = "off"
EXPIRED = "expired"


class DiscountCodeRoute(BaseModel):
    route_id: int
    origin: str
    destination: str


class DiscountCode(BaseModel):
    code_id: int
    code: str
    percent: int
    last_day: date
    all_routes: bool
    routes: list[DiscountCodeRoute]
    active: bool
    # active | off | expired
    status: str
    created_by: Optional[str] = None
    created_at: datetime
    quotes: int
    contracts: int


class DiscountCodeEvent(BaseModel):
    # created | enabled | disabled | last_day
    action: str
    user: Optional[str] = None
    old_last_day: Optional[date] = None
    new_last_day: Optional[date] = None
    created_at: datetime


class DiscountContract(FreightContractResponse):
    # ISK the code took off; 0 when the contract couldn't use it.
    discount: int = 0


class DiscountCodeDetail(BaseModel):
    code: DiscountCode
    history: list[DiscountCodeEvent]
    contracts: list[DiscountContract]
    # Total taken off contracts that were delivered.
    delivered_discount: int


class DiscountCodeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    percent: int = Field(ge=1, le=100)
    last_day: date
    all_routes: bool = True
    route_ids: list[int] = Field(default_factory=list, max_length=500)


class DiscountCodePatch(BaseModel):
    """Only these two change; the code, percentage and routes are fixed."""

    active: Optional[bool] = None
    last_day: Optional[date] = None


def _count(model, field: str):
    """Rows of ``model`` pointing at each code, as a subquery: joining
    both quotes and contracts would multiply them together."""
    rows = (
        model.objects.filter(**{field: OuterRef("pk")})
        .order_by()
        .values(field)
        .annotate(total=Count("pk"))
        .values("total")
    )
    return Coalesce(Subquery(rows, output_field=IntegerField()), 0)


def codes_with_counts():
    return FreightDiscountCode.objects.annotate(
        quote_count=_count(FreightDiscountQuote, "code"),
        contract_count=_count(FreightContractCheck, "discount_code"),
    ).prefetch_related(
        "routes__origin_location", "routes__destination_location"
    )


def user_names(users) -> dict[int, str]:
    """User id -> main character's name, else the username."""
    users = [user for user in users if user is not None]
    names = {user.pk: user.username for user in users}
    for player in EvePlayer.objects.filter(
        user_id__in=names, primary_character__isnull=False
    ).select_related("primary_character"):
        names[player.user_id] = player.primary_character.character_name
    return names


def _place(location) -> str:
    return location.short_name if location is not None else "?"


def code_schema(row, names: dict[int, str]) -> DiscountCode:
    status = ACTIVE
    if eve_date(timezone.now()) > row.last_day:
        status = EXPIRED
    elif not row.active:
        status = OFF
    return DiscountCode(
        code_id=row.pk,
        code=row.code,
        percent=row.percent,
        last_day=row.last_day,
        all_routes=row.all_routes,
        routes=[
            DiscountCodeRoute(
                route_id=route.pk,
                origin=_place(route.origin_location),
                destination=_place(route.destination_location),
            )
            for route in row.routes.all()
        ],
        active=row.active,
        status=status,
        created_by=names.get(row.created_by_id),
        created_at=row.created_at,
        quotes=row.quote_count,
        contracts=row.contract_count,
    )


def one_code_schema(code_id: int) -> DiscountCode:
    row = codes_with_counts().select_related("created_by").get(pk=code_id)
    return code_schema(row, user_names([row.created_by]))
