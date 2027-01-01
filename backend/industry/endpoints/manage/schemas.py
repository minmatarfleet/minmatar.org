from typing import List

from ninja import Schema
from pydantic import Field


class ManageLocationResponse(Schema):
    location_id: int
    location_name: str
    short_name: str
    solar_system_name: str
    staging: bool
    active: bool
    order_count: int


class ManageLocationAdd(Schema):
    location_id: int
    short_name: str | None = Field(default=None, max_length=32)


class ManageLocationPatch(Schema):
    short_name: str | None = Field(default=None, max_length=32)
    active: bool | None = None


class ManageProductResponse(Schema):
    type_id: int
    name: str
    strategy: str
    can_produce: bool


class ManageProductPatch(Schema):
    strategy: str = Field(max_length=16)


class ManageProductAdd(Schema):
    type_ids: List[int] = Field(min_length=1, max_length=20)


class ManageProductList(Schema):
    products: List[ManageProductResponse]
    strategies: List[str]
