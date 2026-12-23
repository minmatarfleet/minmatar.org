"""Shared by the Associates request endpoints."""

from datetime import datetime
from typing import List, Literal, Optional

from ninja import Schema

from applications.associate_checks import Checks, LedCorporation
from applications.associate_tickets import ticket_url
from applications.associates import JOIN_DELAY
from applications.models import AssociateRequest

FixReason = Literal["no_application", "transfers_on", "other"]


class AssociateRequestResponse(Schema):
    id: int
    corporation_id: int
    corporation_name: str
    ceo_character_id: int
    ceo_name: str
    status: Literal["waiting", "fixing", "accepted", "withdrawn"]
    # What to fix; "" unless the status is "fixing".
    fix_reason: str
    fix_note: str
    # The Discord thread; "" while it is being opened.
    ticket_url: str
    # When an accepted corporation is in the alliance.
    joins_at: Optional[datetime] = None


class AssociateCorporationResponse(Schema):
    corporation_id: int
    corporation_name: str
    ceo_character_id: int
    ceo_name: str
    # The open or just accepted request, if there is one.
    request: Optional[AssociateRequestResponse] = None


class AssociateStructureResponse(Schema):
    name: str
    type_id: int
    type_name: str


class AssociateChecksResponse(Schema):
    corporation: AssociateCorporationResponse
    ready: bool
    # The alliance it has to leave first; null when it is in none.
    alliance_id: Optional[int] = None
    alliance_name: str
    # False: the CEO's token can't list its structures, so ask them.
    structures_checked: bool
    structures: List[AssociateStructureResponse]


def request_response(request: AssociateRequest) -> AssociateRequestResponse:
    accepted = request.status == AssociateRequest.STATUS_ACCEPTED
    return AssociateRequestResponse(
        id=request.pk,
        corporation_id=request.corporation_id,
        corporation_name=request.corporation_name,
        ceo_character_id=request.ceo_character_id,
        ceo_name=request.ceo_name,
        status=request.status,
        fix_reason=request.fix_reason,
        fix_note=request.fix_note,
        ticket_url=ticket_url(request),
        joins_at=request.status_since + JOIN_DELAY if accepted else None,
    )


def corporation_response(
    corporation: LedCorporation, request: AssociateRequest | None = None
) -> AssociateCorporationResponse:
    return AssociateCorporationResponse(
        corporation_id=corporation.corporation_id,
        corporation_name=corporation.name,
        ceo_character_id=corporation.ceo_character_id,
        ceo_name=corporation.ceo_name,
        request=request_response(request) if request else None,
    )


def checks_response(checks: Checks) -> AssociateChecksResponse:
    return AssociateChecksResponse(
        corporation=corporation_response(checks.corporation),
        ready=checks.ready,
        alliance_id=checks.corporation.alliance_id,
        alliance_name=checks.alliance_name,
        structures_checked=checks.structures_checked,
        structures=[
            AssociateStructureResponse(
                name=row.name, type_id=row.type_id, type_name=row.type_name
            )
            for row in checks.structures
        ],
    )
