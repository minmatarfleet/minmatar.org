"""PUT /structures/{structure_id}/condition - record what a scout saw."""

from typing import Literal, Optional

from django.utils import timezone
from ninja import Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from intel.services.tasks import can_take, link_delivery
from universe.access import can_see_structure
from universe.router import (
    STRUCTURES_FEATURE,
    UniverseStructure,
    serialize_structures,
    visible_rows,
)

router = Router(tags=["Universe"])


class StructureConditionRequest(Schema):
    # Empty clears it: nothing unusual to report.
    condition: Literal["", "reinforced", "low_power", "abandoned"]
    # The intel task this observation is for, if any.
    task_id: Optional[int] = None


@router.put(
    "/{structure_id}/condition",
    summary="Record the condition a structure was seen in",
    auth=AuthBearer(),
    response={200: UniverseStructure, 403: ErrorResponse, 404: ErrorResponse},
)
def put_structure_condition(
    request, structure_id: int, payload: StructureConditionRequest
):
    if not can_use_feature(request.user, STRUCTURES_FEATURE) or not can_take(
        request.user
    ):
        return 403, ErrorResponse(detail="You cannot record a condition")
    structure = visible_rows(request.user).filter(id=structure_id).first()
    if structure is None or not can_see_structure(request.user, structure):
        return 404, ErrorResponse(detail="Structure not found")
    seen = payload.condition
    structure.condition = seen
    structure.condition_by = request.user if seen else None
    structure.condition_at = timezone.now() if seen else None
    structure.save(update_fields=["condition", "condition_by", "condition_at"])
    link_delivery(request.user, payload.task_id, structure=structure)
    return serialize_structures([structure], request.user)[0]
