"""POST /api/brs/{slug}/rebuild — pull the killmails again."""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer

from battlereports.endpoints import schemas, serializers
from battlereports.endpoints.base import router
from battlereports.endpoints.helpers import managed
from battlereports.models import BattleReportStatus


@router.post(
    "/{slug}/rebuild",
    response={
        200: schemas.BattleReportResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def post_battle_report_rebuild(request, slug: str):
    """Late killmails are added; the mails already in the report, and the
    sides the creator set, are kept. The report stays readable while it
    rebuilds."""
    report, error = managed(request, slug)
    if error:
        return error
    report.status = BattleReportStatus.PENDING
    report.error = ""
    report.save(update_fields=["status", "error", "updated_at"])
    # pylint: disable-next=import-outside-toplevel
    from battlereports.tasks import build_battle_report

    transaction.on_commit(lambda: build_battle_report.delay(report.id))
    return serializers.full(report, request.user)
