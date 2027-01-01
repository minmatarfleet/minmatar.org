"""POST /capitals/targets - track an alliance, or every one in a bloc."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.client import EsiClient
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from intel.affiliations.names import names_for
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
ESI_DOWN = "ESI isn't answering. Try again in a minute."


def _alliance_named(name: str) -> dict[int, str] | None:
    """None when ESI can't be asked."""
    response = EsiClient(None).resolve_universe_ids([name])
    if not response.success():
        return None
    found = (response.results() or {}).get("alliances") or []
    return {int(row["id"]): row["name"] for row in found[:1]}


def _known_alliance(alliance_id: int) -> dict[int, str]:
    """An alliance with a page of its own, by the name it has there."""
    others = IntelEntity.objects.filter(eve_id=alliance_id).exclude(
        kind=IntelEntity.Kind.ALLIANCE
    )
    return {} if others.exists() else names_for([alliance_id])


def _bloc_alliances(bloc_id: int) -> dict[int, str]:
    """The bloc's alliances and their names, from what we already keep."""
    bloc = (
        IntelBloc.objects.select_related("anchor").filter(pk=bloc_id).first()
    )
    if bloc is None:
        return {}
    entities = [
        row.entity
        for row in IntelAffiliation.objects.filter(
            bloc=bloc,
            status=IntelAffiliation.Status.CONFIRMED,
            ended=False,
            entity__kind=IntelEntity.Kind.ALLIANCE,
        ).select_related("entity")
    ]
    if bloc.anchor and bloc.anchor.kind == IntelEntity.Kind.ALLIANCE:
        entities.insert(0, bloc.anchor)
    found = {entity.eve_id: entity.name for entity in entities}
    unnamed = [eve_id for eve_id, name in found.items() if not name]
    if unnamed:
        found.update(names_for(unnamed))
    return found


def _track(alliance_id: int, name: str, user) -> CapitalTarget:
    """The sync reads the founding date before it reads any history."""
    target, _ = CapitalTarget.objects.get_or_create(
        alliance_id=alliance_id,
        defaults={"name": name, "added_by": user},
    )
    if not target.is_active:
        # What was read stays; the sync fills in the time away.
        target.is_active = True
        target.stopped_by = None
        target.stopped_at = None
        target.save(update_fields=["is_active", "stopped_by", "stopped_at"])
    return target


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
        found = _bloc_alliances(payload.bloc_id)
    elif payload.alliance_id:
        found = _known_alliance(payload.alliance_id)
    else:
        found = _alliance_named((payload.name or "").strip())
        if found is None:
            return 400, ErrorResponse(detail=ESI_DOWN)
        if MINMATAR_FLEET_ALLIANCE_ID in found:
            return 400, ErrorResponse(detail="Our own alliance isn't tracked.")
    added = [
        _track(alliance_id, name, request.user).name
        for alliance_id, name in found.items()
        if name and alliance_id != MINMATAR_FLEET_ALLIANCE_ID
    ]
    if not added:
        return 400, ErrorResponse(detail=NOT_FOUND)
    return AddTargetResponse(added=added)
