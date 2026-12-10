"""POST /capitals/targets - track an alliance, or every one in a bloc."""

from __future__ import annotations

from django.utils.dateparse import parse_date

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.client import EsiClient
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from intel.endpoints.affiliations.common import endpoint
from intel.endpoints.capitals.common import FORBIDDEN, can_view
from intel.endpoints.capitals.schemas import (
    AddTargetRequest,
    AddTargetResponse,
)
from intel.models import (
    CapitalTarget,
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
)

NOT_FOUND = "No alliance by that name."


def _id_for_name(name: str) -> int | None:
    response = EsiClient(None).resolve_universe_ids([name])
    if not response.success():
        return None
    found = (response.results() or {}).get("alliances") or []
    return int(found[0]["id"]) if found else None


def _bloc_alliances(bloc_id: int) -> list[int]:
    bloc = (
        IntelBloc.objects.select_related("anchor").filter(pk=bloc_id).first()
    )
    if bloc is None:
        return []
    ids = list(
        IntelAffiliation.objects.filter(
            bloc=bloc,
            status=IntelAffiliation.Status.CONFIRMED,
            entity__kind=IntelEntity.Kind.ALLIANCE,
        ).values_list("entity__eve_id", flat=True)
    )
    if bloc.anchor and bloc.anchor.kind == IntelEntity.Kind.ALLIANCE:
        ids.insert(0, bloc.anchor.eve_id)
    return ids


def _track(alliance_id: int, user) -> CapitalTarget | None:
    existing = CapitalTarget.objects.filter(alliance_id=alliance_id).first()
    if existing:
        if not existing.is_active:
            # Read it again from now: it was not followed while removed.
            existing.is_active = True
            existing.history_cursor = None
            existing.history_complete = False
            existing.save(
                update_fields=[
                    "is_active",
                    "history_cursor",
                    "history_complete",
                ]
            )
        return existing
    response = EsiClient(None).get_alliance(alliance_id)
    if not response.success():
        return None
    data = response.results()
    return CapitalTarget.objects.create(
        alliance_id=alliance_id,
        name=data["name"],
        founded_on=parse_date(str(data.get("date_founded") or "")[:10]),
        added_by=user,
    )


@endpoint(
    "post",
    "/targets",
    summary="Track an alliance's capital pilots",
    auth=AuthBearer(),
    response={
        200: AddTargetResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
)
def post_target(request, payload: AddTargetRequest):
    if not can_view(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    if payload.bloc_id:
        ids = _bloc_alliances(payload.bloc_id)
    else:
        found = _id_for_name((payload.name or "").strip())
        ids = [found] if found else []
    if MINMATAR_FLEET_ALLIANCE_ID in ids and not payload.bloc_id:
        return 400, ErrorResponse(detail="Our own alliance isn't tracked.")
    ids = [i for i in ids if i != MINMATAR_FLEET_ALLIANCE_ID]
    added = [t.name for t in (_track(i, request.user) for i in ids) if t]
    if not added:
        return 400, ErrorResponse(detail=NOT_FOUND)
    return AddTargetResponse(added=added)
