"""Request and response models for the FC's fleet mail endpoints."""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from fleets.helpers.fleet_mail import BODY_MAX_LENGTH, SUBJECT_MAX_LENGTH


class FleetMailRecipients(str, Enum):
    ALL = "all"
    SIGNED_UP = "signed_up"
    ROLE = "role"
    MISSED = "missed"


class FleetMailRole(str, Enum):
    LOGI_ANCHOR = "logi_anchor"
    LINKS = "links"
    CYNO = "cyno"
    SCOUT = "scout"


class CreateFleetMailRequest(BaseModel):
    sender_character_id: int
    subject: str = Field(min_length=1, max_length=SUBJECT_MAX_LENGTH)
    body: str = Field(min_length=1, max_length=BODY_MAX_LENGTH)
    recipients: FleetMailRecipients = FleetMailRecipients.ALL
    # Needed when recipients is "role".
    role: Optional[FleetMailRole] = None
    # Appends the fleet's time, doctrine, AAR and SRP links; built on the
    # server.
    include_details: bool = False


class FleetMailSender(BaseModel):
    character_id: int
    character_name: str
    can_send: bool


class FleetMailBatchResponse(BaseModel):
    id: int
    status: str
    recipients: int
    attempts: int
    error: str
    refused: int
    sent_at: Optional[datetime] = None


class FleetMailRefused(BaseModel):
    character_id: int
    character_name: str


class FleetMailResponse(BaseModel):
    id: int
    subject: str
    sender_character_id: int
    sender_character_name: str
    recipients: str
    role: str
    recipient_count: int
    created_at: datetime
    counts: Dict[str, int]
    batches: List[FleetMailBatchResponse]
    refused_character_ids: List[int]
    refused: List[FleetMailRefused]
    can_retry: bool


class FleetMailOverviewResponse(BaseModel):
    can_mail: bool
    mails_left: int
    max_mails: int
    max_subject_length: int
    max_body_length: int
    senders: List[FleetMailSender]
    recipient_counts: Dict[str, int]
    role_counts: Dict[str, int]
    mails: List[FleetMailResponse]
