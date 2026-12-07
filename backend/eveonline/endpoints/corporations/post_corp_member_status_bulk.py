"""POST /corporations/{corporation_id}/members/status/bulk

Promotes, puts on leave or restores the members picked on the corp Members
tab, with the same rights as the single buttons. Each permitted change is
queued.
"""

from typing import List, Literal

from ninja import Router, Schema
from pydantic import Field

from alliance.helpers.bulk_status import BULK_MAX, bulk_change_status
from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.corporations.permissions import (
    can_promote_corporation_trials,
    can_view_corporation_members,
)
from eveonline.helpers.corporations.profile import load_corporation

router = Router(tags=["Corporations"])


class CorporationMemberStatusBulkRequest(Schema):
    # Alumni stays one pilot at a time: it needs a write-up for each pilot.
    action: Literal["promote", "leave", "restore"]
    character_ids: List[int] = Field(min_length=1, max_length=BULK_MAX)


class CorporationMemberStatusBulkRow(Schema):
    character_id: int
    outcome: Literal[
        "queued", "not_found", "denied", "skipped", "duplicate", "no_discord"
    ]
    detail: str = ""


class CorporationMemberStatusBulkResponse(Schema):
    queued: int
    results: List[CorporationMemberStatusBulkRow]


@router.post(
    "corporations/{corporation_id}/members/status/bulk",
    response={
        200: CorporationMemberStatusBulkResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Promote, put on leave or restore many members",
)
def post_corp_member_status_bulk(
    request,
    corporation_id: int,
    payload: CorporationMemberStatusBulkRequest,
):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_view_corporation_members(request.user, corporation) or (
        payload.action == "promote"
        and not can_promote_corporation_trials(request.user, corporation)
    ):
        return 403, ErrorResponse(detail="Not authorised")
    rows = bulk_change_status(
        request.user, corporation, payload.action, payload.character_ids
    )
    return {
        "queued": sum(1 for row in rows if row.outcome == "queued"),
        "results": [vars(row) for row in rows],
    }
