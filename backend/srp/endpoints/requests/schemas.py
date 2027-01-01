from datetime import datetime
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class SrpCategory(str, Enum):
    LOGISTICS = "logistics"
    SUPPORT = "support"
    DPS = "dps"
    CAPITAL = "capital"


# The width of EveFleetShipReimbursement.comments.
COMMENTS_MAX_LENGTH = 255


class CreateSrpRequest(BaseModel):
    external_killmail_link: str
    fleet_id: int = None
    is_corp_ship: bool = False
    category: Optional[SrpCategory] = None
    # What happened, in the pilot's words. Required: 400 when it is blank.
    comments: Optional[str] = Field(
        default=None, max_length=COMMENTS_MAX_LENGTH
    )
    combat_log_id: Optional[int] = None


REJECTION_REASON_MAX_LENGTH = 500


class UpdateSrpRequest(BaseModel):
    status: Literal["pending", "approved", "rejected", "withdrawn"]
    # Required to reject: why, in the reviewer's words. It goes in the
    # pilot's rejection mail; ignored for every other status.
    reason: Optional[str] = Field(
        default=None, max_length=REJECTION_REASON_MAX_LENGTH
    )


class SrpPaidRequest(BaseModel):
    # False takes back a payment marked by mistake.
    paid: bool


class SrpPatchResult(BaseModel):
    database_update_status: str
    evemail_status: str


class SrpFitModule(BaseModel):
    type_id: Optional[int] = None
    name: str
    quantity: int


class SrpFitCheck(BaseModel):
    """The lost fit beside the closest fit the fleet asked for."""

    # not_listed: the fleet has fits, but none for this hull.
    status: Literal["match", "different", "not_listed"]
    fit_name: str
    # In the fleet's fit and not on the killmail, and the other way round.
    missing: List[SrpFitModule]
    extra: List[SrpFitModule]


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
    # Additive: a rejection's reason and date show to the pilot; who rejected
    # and who reversed it show to SRP processors only.
    denial_reason: Optional[str] = None
    denied_at: Optional[datetime] = None
    denied_by_name: Optional[str] = None
    denial_reversed_at: Optional[datetime] = None
    denial_reversed_by_name: Optional[str] = None
    # Additive: when it was approved and paid. Who did shows to SRP processors
    # only; the approver is null on requests approved before January 2027.
    approved_at: Optional[datetime] = None
    approved_by_name: Optional[str] = None
    paid_at: Optional[datetime] = None
    paid_by_name: Optional[str] = None
    # True when the caller may reject this request as the fleet's FC.
    can_deny: bool = False
    # Additive: checked when the claim was submitted. Null on older claims;
    # fit_check is also null when the fleet had no fits to compare.
    killmail_time: Optional[datetime] = None
    solar_system_name: str = ""
    fit_check: Optional[SrpFitCheck] = None


class SrpRequestListSchema(BaseModel):
    items: List[SrpRequestResponse]
    total: int
    limit: int
    offset: int
    # Additive: with a fleet_id filter, true when the caller may review every
    # request on that fleet (its creator with srp.fleet_deny, or a processor).
    can_review_fleet: bool = False
