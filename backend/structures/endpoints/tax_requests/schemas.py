from datetime import datetime
from typing import List, Literal, Optional

from ninja import Schema
from pydantic import Field

# The service and the website agree on these; a new one is a new column.
TaxField = Literal["facility_tax", "reprocessing_tax", "system_cost_bonus"]


class LocationTaxChange(Schema):
    field: TaxField
    # Fractions (0.025 = 2.5%). None: nobody has set it.
    current: Optional[float]
    proposed: float


class LocationTaxRequestRow(Schema):
    id: int
    location_id: int
    location_name: str
    solar_system_name: str
    changes: List[LocationTaxChange]
    note: str
    status: str
    submitted_by: str
    created_at: datetime


class LocationTaxRequestBody(Schema):
    """Fractions; leave out what isn't changing."""

    facility_tax: Optional[float] = Field(default=None, ge=0, le=1)
    reprocessing_tax: Optional[float] = Field(default=None, ge=0, le=1)
    # Faction warfare change to the system cost index: -0.5 is 50% off.
    system_cost_bonus: Optional[float] = Field(default=None, ge=-1, le=0)
    note: str = Field(default="", max_length=255)
