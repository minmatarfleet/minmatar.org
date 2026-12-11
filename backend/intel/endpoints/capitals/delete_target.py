"""DELETE /capitals/targets/{alliance_id} - stop tracking, keep the pilots."""

from __future__ import annotations

from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.affiliations.common import endpoint
from intel.endpoints.capitals.common import FORBIDDEN, can_view
from intel.models import CapitalTarget


@endpoint(
    "delete",
    "/targets/{alliance_id}",
    summary="Stop tracking an alliance",
    auth=AuthBearer(),
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
)
def delete_target(request, alliance_id: int):
    if not can_view(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    removed = CapitalTarget.objects.filter(
        alliance_id=alliance_id, is_active=True
    ).update(
        is_active=False, stopped_by=request.user, stopped_at=timezone.now()
    )
    if not removed:
        return 404, ErrorResponse(detail="That alliance isn't tracked.")
    return 204, None
