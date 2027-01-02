"""PUT /standings/{kind}/{eve_id} - set where we stand with a group."""

from __future__ import annotations

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import ESI_DOWN, NO_GROUP, endpoint
from intel.endpoints.standings.schemas import DoneResponse, StandingRequest
from intel.models import IntelEntity, IntelStanding
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.flies_with import confirmed_main
from intel.standings.groups import EsiUnavailable, alliance_named, entity_for
from intel.standings.members import is_coalition, joined_problem
from intel.standings.page import main_alliance_problem, set_main_alliance


def _values(payload: StandingRequest, user) -> dict:
    values = {"standing": payload.standing, "set_by": user}
    if payload.standing != IntelStanding.Standing.DEVELOPING:
        values["talking_about"] = ""
    elif payload.talking_about is not None:
        values["talking_about"] = " ".join(payload.talking_about.split())
    return values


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
    if problem := joined_problem(entity):
        return 400, ErrorResponse(detail=problem)
    if is_coalition(entity) and payload.main_alliance:
        return 400, ErrorResponse(detail="A coalition has no main alliance.")
    main = None
    main_name = " ".join((payload.main_alliance or "").split())
    current = confirmed_main(entity)
    # The form always sends the name it was opened with.
    keep = payload.main_alliance is None or (
        current is not None
        and current.bloc.anchor.name.lower() == main_name.lower()
    )
    if main_name and not keep:
        try:
            main = alliance_named(main_name)
        except EsiUnavailable:
            return 400, ErrorResponse(detail=ESI_DOWN)
        if main is None:
            return 400, ErrorResponse(
                detail=f"There's no alliance called {main_name}."
            )
        if problem := main_alliance_problem(entity, main):
            return 400, ErrorResponse(detail=problem)
    with transaction.atomic():
        held = IntelEntity.objects.select_for_update().filter(pk=entity.pk)
        if held.first() is None:
            # A coalition that was just broken up.
            return 404, ErrorResponse(detail=NO_GROUP)
        IntelStanding.objects.update_or_create(
            entity=entity, defaults=_values(payload, request.user)
        )
        if not keep:
            set_main_alliance(entity, main, request.user)
    return {"ok": True}
