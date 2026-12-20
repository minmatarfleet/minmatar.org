"""GET "" - list blueprint originals (BPOs) with owner details. Primary character ID in SQL."""

from typing import List, Optional

from django.db.models import F, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from eveuniverse.models import EveType
from ninja import Query, Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from eveonline.models import (
    EveCharacter,
    EveCharacterBlueprint,
    EveCorporationBlueprint,
    EvePlayer,
)
from industry.endpoints.blueprints.job_status import (
    current_activity_by_item_id,
)
from industry.endpoints.blueprints.schemas import (
    BlueprintOwnerResponse,
    BlueprintOriginalResponse,
)
from industry.endpoints.blueprints.type_name_filter import (
    filter_queryset_by_type_name_icontains,
)

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "summary": (
        "List blueprint originals (BPOs) with owner entity, primary character id, "
        "and whether each item is in a current industry job (in_job / activity_id). "
        "Pass query param q (non-empty) to filter by blueprint type name; omit q for an empty list."
    ),
    "auth": AuthBearer(),
    "response": {
        200: List[BlueprintOriginalResponse],
        403: ErrorResponse,
    },
}

router = Router(tags=["Industry - Blueprints"])


def get_blueprints(
    request,
    q: Optional[str] = Query(
        None,
        description=(
            "Blueprint type name substring (case-insensitive). "
            "Empty or omitted returns an empty list."
        ),
    ),
) -> List[BlueprintOriginalResponse]:
    denied = community_denied(request.user)
    if denied:
        return denied
    search = (q or "").strip()
    if not search:
        return []

    # Two single-level Subqueries so OuterRef resolves to blueprint queryset (no nested OuterRef)
    # 1) primary_character_pk = EvePlayer.primary_character_id for owner's user_id
    # 2) primary_character_id = EveCharacter.character_id for that pk
    char_bpos = (
        filter_queryset_by_type_name_icontains(
            EveCharacterBlueprint.objects.filter(quantity=-1), search
        )
        .select_related("character")
        .annotate(
            _owner_user_id=F("character__user_id"),
            entity_id=F("character__character_id"),
            entity_type=Value("character"),
        )
        .annotate(
            _primary_pk=Subquery(
                EvePlayer.objects.filter(
                    user_id=OuterRef("_owner_user_id")
                ).values("primary_character_id")[:1]
            )
        )
        .annotate(
            primary_character_id=Subquery(
                EveCharacter.objects.filter(id=OuterRef("_primary_pk")).values(
                    "character_id"
                )[:1]
            )
        )
        .annotate(
            blueprint_type_name=Coalesce(
                Subquery(
                    EveType.objects.filter(id=OuterRef("type_id")).values(
                        "name"
                    )[:1]
                ),
                Value(""),
            )
        )
        .order_by("type_id", "item_id")
    )

    corp_bpos = (
        filter_queryset_by_type_name_icontains(
            EveCorporationBlueprint.objects.filter(quantity=-1), search
        )
        .select_related("corporation", "corporation__ceo")
        .annotate(
            _owner_user_id=F("corporation__ceo__user_id"),
            entity_id=F("corporation__corporation_id"),
            entity_type=Value("corporation"),
        )
        .annotate(
            _primary_pk=Subquery(
                EvePlayer.objects.filter(
                    user_id=OuterRef("_owner_user_id")
                ).values("primary_character_id")[:1]
            )
        )
        .annotate(
            primary_character_id=Subquery(
                EveCharacter.objects.filter(id=OuterRef("_primary_pk")).values(
                    "character_id"
                )[:1]
            )
        )
        .annotate(
            blueprint_type_name=Coalesce(
                Subquery(
                    EveType.objects.filter(id=OuterRef("type_id")).values(
                        "name"
                    )[:1]
                ),
                Value(""),
            )
        )
        .order_by("type_id", "item_id")
    )

    out: List[BlueprintOriginalResponse] = []
    for row in char_bpos:
        name = row.blueprint_type_name
        out.append(
            BlueprintOriginalResponse(
                item_id=row.item_id,
                type_id=row.type_id,
                blueprint_name=name,
                type_name=name,
                location_id=row.location_id,
                location_flag=row.location_flag,
                material_efficiency=row.material_efficiency,
                time_efficiency=row.time_efficiency,
                runs=row.runs,
                owner=BlueprintOwnerResponse(
                    entity_id=row.entity_id,
                    entity_type=row.entity_type,
                    primary_character_id=getattr(
                        row, "primary_character_id", None
                    ),
                ),
            )
        )
    for row in corp_bpos:
        name = row.blueprint_type_name
        out.append(
            BlueprintOriginalResponse(
                item_id=row.item_id,
                type_id=row.type_id,
                blueprint_name=name,
                type_name=name,
                location_id=row.location_id,
                location_flag=row.location_flag,
                material_efficiency=row.material_efficiency,
                time_efficiency=row.time_efficiency,
                runs=row.runs,
                owner=BlueprintOwnerResponse(
                    entity_id=row.entity_id,
                    entity_type=row.entity_type,
                    primary_character_id=getattr(
                        row, "primary_character_id", None
                    ),
                ),
            )
        )

    activities = current_activity_by_item_id(r.item_id for r in out)
    for row in out:
        activity_id = activities.get(row.item_id)
        if activity_id is not None:
            row.in_job = True
            row.activity_id = activity_id
    return out


router.get(PATH, **ROUTE_SPEC)(get_blueprints)
