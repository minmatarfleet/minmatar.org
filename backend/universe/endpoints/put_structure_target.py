"""PUT /structures/{structure_id}/target - mark or unmark a target."""

from django.utils import timezone
from ninja import Field, Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from intel.services.tasks import can_manage
from universe.access import can_see_structure
from universe.router import (
    STRUCTURES_FEATURE,
    UniverseStructure,
    serialize_structures,
    visible_rows,
)

router = Router(tags=["Universe"])


class StructureTargetRequest(Schema):
    is_target: bool
    note: str = Field("", max_length=200)


@router.put(
    "/{structure_id}/target",
    summary="Put a structure on the hitlist, or take it off",
    auth=AuthBearer(),
    response={200: UniverseStructure, 403: ErrorResponse, 404: ErrorResponse},
)
def put_structure_target(
    request, structure_id: int, payload: StructureTargetRequest
):
    if not can_use_feature(request.user, STRUCTURES_FEATURE) or not can_manage(
        request.user
    ):
        return 403, ErrorResponse(detail="You cannot mark targets")
    structure = visible_rows(request.user).filter(id=structure_id).first()
    if structure is None or not can_see_structure(request.user, structure):
        return 404, ErrorResponse(detail="Structure not found")
    marked = payload.is_target
    structure.is_target = marked
    structure.target_note = payload.note.strip() if marked else ""
    structure.targeted_by = request.user if marked else None
    structure.targeted_at = timezone.now() if marked else None
    structure.save(
        update_fields=[
            "is_target",
            "target_note",
            "targeted_by",
            "targeted_at",
        ]
    )
    return serialize_structures([structure], request.user)[0]
