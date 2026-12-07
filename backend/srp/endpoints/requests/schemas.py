from datetime import datetime
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class SrpCategory(str, Enum):
    LOGISTICS = "logistics"
    SUPPORT = "support"
    DPS = "dps"
    CAPITAL = "capital"


class CreateSrpRequest(BaseModel):
    external_killmail_link: str
    fleet_id: int = None
    is_corp_ship: bool = False
    category: Optional[SrpCategory] = None
    comments: Optional[str] = None
    combat_log_id: Optional[int] = None


REJECTION_REASON_MAX_LENGTH = 500


class UpdateSrpRequest(BaseModel):
    status: Literal["pending", "approved", "rejected", "withdrawn"]
    # Required to reject: why, in the reviewer's words. It goes in the
    # pilot's rejection mail; ignored for every other status.
    reason: Optional[str] = Field(
        default=None, max_length=REJECTION_REASON_MAX_LENGTH
    )


class SrpPatchResult(BaseModel):
    database_update_status: str
    evemail_status: str


class SrpRequestResponse(BaseModel):
    """One ship reimbursement / SRP request."""

    id: int
    fleet_id: Optional[int] = None
    external_killmail_link: str
    status: str
    character_id: int
    character_name: str
    primary_character_id: int
    primary_character_name: str
    ship_type_id: int
    ship_name: str
    killmail_id: int
    amount: int
    is_corp_ship: bool
    corp_id: Optional[int] = None
    category: Optional[SrpCategory] = None
    comments: Optional[str] = None
    combat_log_id: Optional[int] = None
    not_tracked_in_fleet: bool = False
    # Additive: lets lists title a fleet group by its date, not only its ID.
    fleet_start_time: Optional[datetime] = None


class SrpRequestListSchema(BaseModel):
    items: List[SrpRequestResponse]
    total: int
    limit: int
    offset: int
