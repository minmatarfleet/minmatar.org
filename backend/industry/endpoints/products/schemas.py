"""Schemas for industry products endpoints."""

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel


class IndustryProductRef(BaseModel):
    """Minimal product reference for relations (supplied_for, supplies)."""

    id: int
    type_id: int
    name: str


class CharacterProducerRef(BaseModel):
    """Character producing this product type (industry jobs, planetary, and/or mining; total_value_isk aggregated)."""

    id: int
    name: str
    total_value_isk: float = 0.0


class CorporationProducerRef(BaseModel):
    """Corporation with industry jobs producing this product type (Eve corporation_id, name)."""

    id: int
    name: str
    total_value_isk: float = 0.0


class IndustryProductListItem(BaseModel):
    """One industry product in list: type, strategy, volume, blueprint/reaction, relations.

    Producers are omitted from the list payload; fetch via GET /products/{id}.
    """

    id: int
    type_id: int
    name: str
    strategy: str
    tab: str  # "ships" | "components" | "materials"
    kind: str
    volume: Optional[float] = None
    blueprint_or_reaction_type_id: Optional[int] = None
    supplied_for: List[IndustryProductRef] = []
    supplies: List[IndustryProductRef] = []


class ProductMaterial(BaseModel):
    """One input of a product's blueprint or reaction, for one run."""

    type_id: int
    name: str
    quantity: int
    # Set when the input is a tracked product, so pages can link to it.
    product_id: Optional[int] = None


class IndustryProductDetail(BaseModel):
    """Full industry product detail: all fields plus supplied_for, supplies, producers."""

    id: int
    type_id: int
    name: str
    strategy: str
    tab: str  # "ships" | "components" | "materials"
    kind: str
    volume: Optional[float] = None
    blueprint_or_reaction_type_id: Optional[int] = None
    supplied_for: List[IndustryProductRef] = []
    supplies: List[IndustryProductRef] = []
    # One run of its blueprint or reaction, which makes ``units_per_run``.
    made_from: List[ProductMaterial] = []
    units_per_run: int = 1
    # Empty unless the caller is a community member.
    character_producers: List[CharacterProducerRef] = []
    corporation_producers: List[CorporationProducerRef] = []


class ProductBuilder(BaseModel):
    """A pilot (collapsed to their main) who built it in the window."""

    character_id: int
    character_name: str
    units: int


class ProductWay(BaseModel):
    """One way a product moves: a month's average over the last 90 days."""

    way: str  # "market" | "contracts" | "orders" | "builds" | "buyback"
    units: float = 0
    isk: float = 0


class ProductMoved(BaseModel):
    isk: float = 0
    units: float = 0
    ways: List[ProductWay] = []


class ProductMovedItem(BaseModel):
    """One row of the Supply Chain list."""

    id: int
    type_id: int
    name: str
    tab: str
    kind: str
    moved: ProductMoved


class ProductsMoved(BaseModel):
    """What every product moves. ``ready`` is false while it computes."""

    ready: bool
    products: List[ProductMovedItem] = []


class ProductWeek(BaseModel):
    week_start: datetime
    isk: List[float] = []  # in the order of ``moved.ways``


class ProductUse(BaseModel):
    """Something our builds made with this product."""

    type_id: int
    name: str
    units: float  # used a month
    product_id: Optional[int] = None


class ProductSource(BaseModel):
    """An ore or ice this material refines from, unrefined and uncompressed."""

    type_id: int
    name: str
    units: int  # in 1,000 m³ of it, at a perfect yield


class ProductForSale(BaseModel):
    market_units: int = 0
    lowest_price: Optional[float] = None
    contracts: Optional[int] = None  # ships only


class ProductNeed(BaseModel):
    """An open order line that still needs a builder."""

    order_id: int
    units: int
    needed_by: date
    system_name: str = ""


class ProductInsights(BaseModel):
    """What a product moves and who builds it, cached except ``needed``.
    ``ready`` is false while they compute."""

    ready: bool
    generated_at: Optional[datetime] = None
    tab: str = ""
    kind: str = ""
    moved: ProductMoved = ProductMoved()
    weekly: List[ProductWeek] = []
    builders: List[ProductBuilder] = []
    used_in: List[ProductUse] = []
    mined_from: List[ProductSource] = []
    for_sale: ProductForSale = ProductForSale()
    needed: List[ProductNeed] = []
