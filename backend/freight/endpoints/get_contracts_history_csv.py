"""GET /contracts/history/csv – detailed finished freight contracts CSV."""

from datetime import datetime, timezone as dt_timezone

from django.http import HttpResponse
from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from freight.helpers.permissions import can_view_all_contracts
from freight.helpers.contracts_csv import render_freight_history_csv
from freight.models import FreightContract

router = Router(tags=["Freight"])


@router.get(
    "/history/csv",
    auth=AuthBearer(),
    description=(
        "Download finished freight contracts as CSV with full location, "
        "character, corporation, and date detail. Freighters and freight "
        "managers only."
    ),
    response={200: None, 401: ErrorResponse, 403: ErrorResponse},
)
def get_contracts_history_csv(request):
    if not can_view_all_contracts(request.user):
        return 403, ErrorResponse(
            detail="Freight contract export is for freighters"
        )
    contracts = list(
        FreightContract.objects.visible_to(request.user)
        .finished()
        .order_by("-date_completed")
    )
    csv_text = render_freight_history_csv(contracts)
    stamp = datetime.now(dt_timezone.utc).strftime("%Y%m%d")
    response = HttpResponse(
        csv_text,
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="freight-contracts-history-{stamp}.csv"'
    )
    return response
