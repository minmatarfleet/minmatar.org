"""The group's membership audit log, newest first."""

from typing import List

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.memberships.review_common import GROUP, managed_group
from tribes.endpoints.memberships.review_schemas import AuditEventSchema
from tribes.helpers.membership_review import audit_log

router = Router(tags=["Tribes - Memberships"])


@router.get(
    f"{GROUP}/membership-audit",
    summary="Every membership change in the group, newest first.",
    response={
        200: List[AuditEventSchema],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_membership_audit(request, tribe_id: int, group_id: int):
    group, error = managed_group(request, tribe_id, group_id)
    if error:
        return error
    return 200, audit_log(group)
