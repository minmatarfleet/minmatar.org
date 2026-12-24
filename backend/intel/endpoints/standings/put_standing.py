"""PUT /standings/{kind}/{eve_id} - set where we stand with a group."""

from __future__ import annotations

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import ESI_DOWN, NO_GROUP, endpoint
from intel.endpoints.standings.schemas import DoneResponse, StandingRequest
from intel.models import IntelStanding
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.groups import EsiUnavailable, alliance_named, entity_for
from intel.standings.page import set_main_alliance


@endpoint(
    "put",
    "/{kind}/{int:eve_id}",
    summary="Set where we stand with a group",
    auth=AuthBearer(),
    response={
        200: DoneResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def put_standing(request, kind: str, eve_id: int, payload: StandingRequest):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    entity = entity_for(kind, eve_id)
    if entity is None:
        return 404, ErrorResponse(detail=NO_GROUP)
    main = None
    main_name = " ".join((payload.main_alliance or "").split())
    if main_name:
        try:
            main = alliance_named(main_name)
        except EsiUnavailable:
            return 400, ErrorResponse(detail=ESI_DOWN)
        if main is None:
            return 400, ErrorResponse(
                detail=f"There's no alliance called {main_name}."
            )
        if main.pk == entity.pk:
            return 400, ErrorResponse(
                detail="A group can't be its own main alliance."
            )
    with transaction.atomic():
        IntelStanding.objects.update_or_create(
            entity=entity,
            defaults={"standing": payload.standing, "set_by": request.user},
        )
        if payload.main_alliance is not None:
            set_main_alliance(entity, main, request.user)
    return {"ok": True}
