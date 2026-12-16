"""DELETE /api/brs/{slug} — the creator deletes a report."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from battlereports.endpoints.base import router
from battlereports.endpoints.helpers import managed


@router.delete(
    "/{slug}",
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
)
def delete_battle_report(request, slug: str):
    """Soft delete: the link answers 404 from now on."""
    report, error = managed(request, slug)
    if error:
        return error
    report.delete()
    return 204, None
