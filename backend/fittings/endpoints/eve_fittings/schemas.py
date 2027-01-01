from datetime import datetime
from typing import List

from pydantic import BaseModel, field_validator

from fittings.fleet_role import FleetRole
from fittings.known_fitting import KnownFitting
from fittings.models import FittingTag


class RefitResponse(BaseModel):
    """Refit API Response"""

    id: int
    name: str
    eft_format: str
    description: str
    created_at: datetime
    updated_at: datetime


class FittingResponse(BaseModel):
    """Fittings API Response"""

    id: int
    name: str
    ship_id: int
    description: str
    created_at: datetime
    updated_at: datetime
    eft_format: str
    minimum_pod: str
    recommended_pod: str
    latest_version: str
    known_key: str | None = None
    fleet_role: FleetRole | None = None
    tags: List[str]
    # The areas of the fittings page it is listed in, in the page's order,
    # and how it is flown. Both come from its tags.
    areas: List[FittingTag] = []
    style: FittingTag | None = None
    # Whether a Navy gate lets its hull in. Only the list of fittings says.
    navy_gate: bool | None = None
    refits: List[RefitResponse]

    @field_validator("tags")
    @classmethod
    def tags_must_be_known(cls, v: List[str]) -> List[str]:
        allowed = {c.value for c in FittingTag}
        for tag in v:
            if tag not in allowed:
                raise ValueError(f"invalid fitting tag: {tag!r}")
        return v

    @field_validator("known_key")
    @classmethod
    def known_key_must_be_known(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        allowed = {c.value for c in KnownFitting}
        if v not in allowed:
            raise ValueError(f"invalid known fitting key: {v!r}")
        return v
