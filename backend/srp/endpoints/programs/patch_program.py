"""PATCH {program_id} - put a hull on another fleet role's card."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from manage_hub.changes import saving
from srp.endpoints.programs.schemas import (
    ProgramFleetRoleResponse,
    UpdateProgramRequest,
)
from srp.models import ShipReimbursementProgram

PATH = "{int:program_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: ProgramFleetRoleResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def patch_program(request, program_id: int, payload: UpdateProgramRequest):
    denied = require_feature(request.user, "srp.programs.manage")
    if denied:
        return denied
    program = ShipReimbursementProgram.objects.filter(id=program_id).first()
    if not program:
        return 404, {"detail": "Program not found"}
    program.fleet_role = payload.fleet_role
    with saving(request.user, program):
        program.save(update_fields=["fleet_role", "updated_at"])
    return {"program_id": program.id, "fleet_role": program.fleet_role}
