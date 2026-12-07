"""POST /affiliations - add an affiliation by hand."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.client import EsiClient
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from intel.affiliations import resolve
from intel.affiliations.names import names_for
from intel.endpoints.affiliations.common import (
    FORBIDDEN,
    affiliation_out,
    can_manage,
    endpoint,
)
from intel.endpoints.affiliations.schemas import (
    AffiliationSchema,
    ManualAffiliationRequest,
)
from intel.models import IntelAffiliation, IntelBloc, IntelEntity

ESI_ID_KEYS = {
    "alliance": "alliances",
    "corporation": "corporations",
    "character": "characters",
}


class EsiUnavailable(Exception):
    """ESI didn't answer the name lookup."""


def _local_id(kind: str, name: str) -> int | None:
    """Names we already hold: our own tables, then intel's (#3458)."""
    if kind == "alliance":
        found = EveAlliance.objects.filter(name__iexact=name).values_list(
            "alliance_id", flat=True
        )
    elif kind == "corporation":
        found = EveCorporation.objects.filter(name__iexact=name).values_list(
            "corporation_id", flat=True
        )
    else:
        found = EveCharacter.objects.filter(
            character_name__iexact=name
        ).values_list("character_id", flat=True)
    eve_id = found.first()
    if eve_id:
        return int(eve_id)
    eve_id = (
        IntelEntity.objects.filter(kind=kind, name__iexact=name)
        .values_list("eve_id", flat=True)
        .first()
    )
    return int(eve_id) if eve_id else None


def _resolve_id(kind: str, name: str) -> int | None:
    name = name.strip()
    if eve_id := _local_id(kind, name):
        return eve_id
    response = EsiClient(None).resolve_universe_ids([name])
    if not response.success():
        raise EsiUnavailable()
    for row in (response.results() or {}).get(ESI_ID_KEYS[kind]) or []:
        if row.get("name", "").lower() == name.lower():
            return int(row["id"])
    return None


@endpoint(
    "post",
    "",
    summary="Add an affiliation by hand",
    description=(
        "Name the subject by EVE id or exact name, and the bloc by id or a "
        "new name. Hand-made affiliations are confirmed."
    ),
    auth=AuthBearer(),
    response={200: AffiliationSchema, 400: ErrorResponse, 403: ErrorResponse},
)
def post_affiliation(request, payload: ManualAffiliationRequest):
    if not can_manage(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    eve_id = payload.eve_id
    if not eve_id and payload.name:
        try:
            eve_id = _resolve_id(payload.kind, payload.name)
        except EsiUnavailable:
            return 400, ErrorResponse(
                detail="ESI didn't respond. Try again, or use the EVE id."
            )
    if not eve_id:
        return 400, ErrorResponse(detail=f"No {payload.kind} by that name.")
    new_name = " ".join((payload.new_bloc_name or "").split())[:128]
    if not payload.bloc_id and not new_name:
        return 400, ErrorResponse(detail="Pick a bloc or name a new one.")
    # Everything that can refuse runs before anything is written (#3458).
    bloc = None
    if payload.bloc_id:
        bloc = IntelBloc.objects.filter(pk=payload.bloc_id).first()
        if bloc is None:
            return 400, ErrorResponse(detail="No such bloc.")
        existing = IntelEntity.objects.filter(
            kind=payload.kind, eve_id=eve_id
        ).first()
        if existing is not None and bloc.anchor_id == existing.pk:
            return 400, ErrorResponse(
                detail=(
                    f"{existing.name} is the group {bloc.name} is named after."
                )
            )
    elif IntelBloc.objects.filter(name__iexact=new_name).exists():
        return 400, ErrorResponse(
            detail=f"There's already a bloc called {new_name}. Pick it instead."
        )
    with transaction.atomic():
        entity, _ = IntelEntity.objects.get_or_create(
            kind=payload.kind, eve_id=eve_id
        )
        if not entity.name:
            entity.name = names_for([eve_id]).get(eve_id, "")
            entity.save(update_fields=["name", "updated_at"])
        if bloc is None:
            bloc = IntelBloc.objects.create(name=new_name, manual=True)
        row, _ = IntelAffiliation.objects.update_or_create(
            entity=entity,
            bloc=bloc,
            defaults={
                "relation": payload.relation,
                "status": IntelAffiliation.Status.CONFIRMED,
                "source": IntelAffiliation.Source.MANUAL,
                "confidence": 1.0,
                "ended": False,
                "note": " ".join(payload.note.split())[:200],
                "decided_by": request.user,
                "decided_at": timezone.now(),
            },
        )
        IntelAffiliation.objects.filter(
            entity=entity, status=IntelAffiliation.Status.SUGGESTED
        ).exclude(pk=row.pk).delete()
    resolve.invalidate()
    return affiliation_out(row)
