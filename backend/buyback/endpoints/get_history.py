"""GET /history – sales to buyback and purchases from it, in one list."""

from typing import Literal, Optional

from ninja import Query, Router

from app.paging import MAX_OFFSET
from authentication import AuthLenient
from buyback.endpoints.purchase.serialization import order_response
from buyback.endpoints.schemas import (
    BuybackHistoryResponse,
    BuybackHistoryRowResponse,
    BuybackHistoryStatsResponse,
)
from buyback.helpers.history import HistoryRow, buyback_history

router = Router(tags=["Buyback"])

DEFAULT_LIMIT = 50
MAX_LIMIT = 100


def _row_response(row: HistoryRow) -> BuybackHistoryRowResponse:
    return BuybackHistoryRowResponse(
        kind=row.kind,
        source=row.source,
        id=row.id,
        status=row.status,
        created_at=row.created_at.isoformat(),
        pilot_id=row.pilot_id,
        pilot_name=row.pilot_name,
        pilot_is_corporation=row.pilot_is_corporation,
        location_name=row.location_name,
        volume=row.volume,
        price=row.price,
        accepted_by_id=row.accepted_by_id,
        accepted_by_name=row.accepted_by_name,
        order=order_response(row.order) if row.order else None,
    )


@router.get(
    "/history",
    auth=AuthLenient(),
    description=(
        "Outstanding buyback sales and purchases, and the finished ones a "
        "page at a time, newest first. Members see every trade; anyone else "
        "sees only their own (`own_only`). Pending purchase orders show only "
        "to the pilot who placed them and the buyback team. `order` also returns "
        "that finished or cancelled order, if the viewer may see it."
    ),
    response=BuybackHistoryResponse,
)
def get_history(
    request,
    kind: Literal["", "sell", "buy"] = Query(""),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    order: Optional[int] = Query(None),
):
    history = buyback_history(
        request.auth, kind=kind, limit=limit, offset=offset, order_id=order
    )
    stats = history.stats
    return BuybackHistoryResponse(
        outstanding=[_row_response(row) for row in history.outstanding],
        finished=[_row_response(row) for row in history.finished],
        finished_total=history.finished_total,
        limit=limit,
        offset=offset,
        stats=BuybackHistoryStatsResponse(
            outstanding_count=stats.outstanding_count,
            finished_count=stats.finished_count,
            average_processing_seconds=stats.average_processing_seconds,
            updated_at=(
                stats.updated_at.isoformat() if stats.updated_at else None
            ),
            window_days=stats.window_days,
        ),
        can_manage=history.can_manage,
        own_only=history.own_only,
        linked_order=(
            _row_response(history.linked_order)
            if history.linked_order
            else None
        ),
        linked_order_missing=history.linked_order_missing,
    )
