"""PATCH /api/brs/{slug} — title, description, visibility and sides."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from battlereports.endpoints import schemas, serializers
from battlereports.endpoints.base import router
from battlereports.endpoints.helpers import managed
from battlereports.models import BattleReportVisibility
from battlereports.services import report as report_service
from battlereports.services import text


@router.patch(
    "/{slug}",
    response={
        200: schemas.BattleReportResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def patch_battle_report(
    request, slug: str, payload: schemas.BattleReportPatchRequest
):
    """The creator edits the report. ``sides`` replaces the saved sides
    (any number, each named, groups moved between them); ``reset_sides``
    goes back to the automatic split; ``move`` moves one group to another
    side and keeps the rest."""
    report, error = managed(request, slug)
    if error:
        return error
    fields = []
    try:
        text.check(
            payload.title or "",
            payload.description or "",
            *[side.name for side in payload.sides or []],
        )
    except text.TextError as exc:
        return 400, {"detail": str(exc)}
    if payload.title is not None:
        report.title = payload.title.strip()
        fields.append("title")
    if payload.description is not None:
        report.description = payload.description.strip()
        fields.append("description")
    if payload.visibility is not None:
        if payload.visibility not in BattleReportVisibility.values:
            return 400, {"detail": "Pick who can open the report."}
        report.visibility = payload.visibility
        fields.append("visibility")
    try:
        if _apply_sides(report, payload):
            fields.append("sides")
    except ValueError as exc:
        return 400, {"detail": str(exc)}
    if fields:
        report.save(update_fields=[*fields, "updated_at"])
    return serializers.full(report, request.user)


def _apply_sides(report, payload: schemas.BattleReportPatchRequest) -> bool:
    """Set ``report.sides`` from the PATCH; True when it changed. Raises
    ValueError for the pilot."""
    if payload.reset_sides:
        report.sides = None
        return True
    if payload.move is not None:
        report.sides = report_service.move_group(
            report.killmails or [],
            report.names or {},
            report.sides,
            payload.move.group,
            payload.move.side,
        )
        return True
    if payload.sides is not None:
        report.sides = report_service.clean_sides(
            [side.model_dump() for side in payload.sides],
            report_service.group_ids(report.killmails or []),
        )
        return True
    return False
