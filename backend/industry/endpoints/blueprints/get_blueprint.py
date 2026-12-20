"""GET /{item_id} - one blueprint by ESI item_id with current and historical industry jobs."""

from __future__ import annotations

from typing import List, Tuple

from django.db.models import QuerySet
from eveuniverse.models import EveType

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from eveonline.helpers.characters.identity import (
    primary_characters_for_characters,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterBlueprint,
    EveCharacterIndustryJob,
    EveCorporationBlueprint,
    EveCorporationIndustryJob,
)
from industry.endpoints.blueprints.job_status import CURRENT_JOB_STATUSES
from industry.endpoints.blueprints.schemas import (
    BlueprintDetailResponse,
    BlueprintIndustryJobResponse,
    BlueprintOwnerResponse,
)

PATH = "{int:item_id}"
METHOD = "get"
ROUTE_SPEC = {
    "summary": (
        "Get a single blueprint by ESI item_id with current and historical "
        "industry jobs (from synced character and corporation job data)."
    ),
    "auth": AuthBearer(),
    "response": {
        200: BlueprintDetailResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def _primary_eve_character_id(character: EveCharacter | None) -> int | None:
    """EVE id of the main of whoever owns ``character``."""
    if character is None:
        return None
    main = primary_characters_for_characters([character.character_id]).get(
        character.character_id
    )
    return main.character_id if main else None


def _char_job_to_response(
    job: EveCharacterIndustryJob,
) -> BlueprintIndustryJobResponse:
    ch = job.character
    return BlueprintIndustryJobResponse(
        job_id=job.job_id,
        source="character",
        activity_id=job.activity_id,
        blueprint_type_id=job.blueprint_type_id,
        status=job.status,
        installer_id=job.installer_id,
        start_date=job.start_date,
        end_date=job.end_date,
        completed_date=job.completed_date,
        duration=job.duration,
        runs=job.runs,
        licensed_runs=job.licensed_runs,
        cost=job.cost,
        location_id=job.location_id,
        output_location_id=job.output_location_id,
        blueprint_location_id=job.blueprint_location_id,
        facility_id=job.facility_id,
        character_id=ch.character_id,
        character_name=ch.character_name,
        corporation_id=None,
        corporation_name=None,
    )


def _corp_job_to_response(
    job: EveCorporationIndustryJob,
) -> BlueprintIndustryJobResponse:
    corp = job.corporation
    return BlueprintIndustryJobResponse(
        job_id=job.job_id,
        source="corporation",
        activity_id=job.activity_id,
        blueprint_type_id=job.blueprint_type_id,
        status=job.status,
        installer_id=job.installer_id,
        start_date=job.start_date,
        end_date=job.end_date,
        completed_date=job.completed_date,
        duration=job.duration,
        runs=job.runs,
        licensed_runs=job.licensed_runs,
        cost=job.cost,
        location_id=job.location_id,
        output_location_id=job.output_location_id,
        blueprint_location_id=job.blueprint_location_id,
        facility_id=job.facility_id,
        character_id=None,
        character_name=None,
        corporation_id=corp.corporation_id,
        corporation_name=corp.name or None,
    )


def _collect_jobs(item_id: int) -> List[BlueprintIndustryJobResponse]:
    char_qs: QuerySet[EveCharacterIndustryJob] = (
        EveCharacterIndustryJob.objects.filter(blueprint_id=item_id)
        .select_related("character")
        .order_by("-end_date", "-job_id")
    )
    corp_qs: QuerySet[EveCorporationIndustryJob] = (
        EveCorporationIndustryJob.objects.filter(blueprint_id=item_id)
        .select_related("corporation")
        .order_by("-end_date", "-job_id")
    )
    rows: List[BlueprintIndustryJobResponse] = [
        _char_job_to_response(j) for j in char_qs
    ]
    rows.extend(_corp_job_to_response(j) for j in corp_qs)
    rows.sort(key=lambda r: (r.end_date, r.job_id), reverse=True)
    return rows


def _split_current_historical(
    jobs: List[BlueprintIndustryJobResponse],
) -> Tuple[
    List[BlueprintIndustryJobResponse], List[BlueprintIndustryJobResponse]
]:
    current: List[BlueprintIndustryJobResponse] = []
    historical: List[BlueprintIndustryJobResponse] = []
    for j in jobs:
        if j.status in CURRENT_JOB_STATUSES:
            current.append(j)
        else:
            historical.append(j)
    return current, historical


def get_blueprint(request, item_id: int):
    denied = community_denied(request.user)
    if denied:
        return denied
    char_bp = (
        EveCharacterBlueprint.objects.filter(item_id=item_id)
        .select_related("character")
        .first()
    )
    corp_bp = None
    if char_bp is None:
        corp_bp = (
            EveCorporationBlueprint.objects.filter(item_id=item_id)
            .select_related("corporation", "corporation__ceo")
            .first()
        )
    if char_bp is None and corp_bp is None:
        return 404, ErrorResponse(
            detail=f"Blueprint item_id {item_id} not found."
        )

    if char_bp is not None:
        ch = char_bp.character
        type_name = (
            EveType.objects.filter(pk=char_bp.type_id)
            .values_list("name", flat=True)
            .first()
            or ""
        )
        owner = BlueprintOwnerResponse(
            entity_id=ch.character_id,
            entity_type="character",
            primary_character_id=_primary_eve_character_id(ch),
        )
        bp = char_bp
    else:
        corp = corp_bp.corporation
        ceo = corp.ceo
        type_name = (
            EveType.objects.filter(pk=corp_bp.type_id)
            .values_list("name", flat=True)
            .first()
            or ""
        )
        owner = BlueprintOwnerResponse(
            entity_id=corp.corporation_id,
            entity_type="corporation",
            primary_character_id=_primary_eve_character_id(ceo),
        )
        bp = corp_bp

    jobs = _collect_jobs(item_id)
    current_jobs, historical_jobs = _split_current_historical(jobs)

    return 200, BlueprintDetailResponse(
        item_id=bp.item_id,
        type_id=bp.type_id,
        blueprint_name=type_name,
        type_name=type_name,
        location_id=bp.location_id,
        location_flag=bp.location_flag,
        material_efficiency=bp.material_efficiency,
        time_efficiency=bp.time_efficiency,
        quantity=bp.quantity,
        runs=bp.runs,
        is_original=bp.quantity == -1,
        owner=owner,
        in_job=bool(current_jobs),
        activity_id=current_jobs[0].activity_id if current_jobs else None,
        current_jobs=current_jobs,
        historical_jobs=historical_jobs,
    )
