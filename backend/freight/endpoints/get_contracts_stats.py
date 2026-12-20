"""GET /contracts/stats – aggregate freight contract metrics for the active list UI."""

from datetime import timedelta
from typing import Optional

from django.db.models import Q
from django.utils import timezone
from ninja import Router

from authentication import AuthLenient
from eveonline.helpers.characters.identity import owner_user_ids
from freight.models import FreightContract, freight_corporation_id
from freight.endpoints.schemas import FreightContractsStatsResponse

router = Router(tags=["Freight"])

METRICS_WINDOW_DAYS = 30


def _active_haulers_count(contracts, since) -> int:
    """Distinct haulers active in the metrics window.

    Prefer collapsing alts to one User when linked. Acceptors without a site
    user (or missing EveCharacter row) still count once by acceptor_id so the
    metric matches who appears in the servicing column.
    """
    acceptor_ids = {
        int(aid)
        for aid in contracts.filter(acceptor_id__isnull=False)
        .exclude(acceptor_id=freight_corporation_id())
        .exclude(acceptor_id=0)
        .filter(
            Q(status="finished", date_completed__gte=since)
            | Q(status="in_progress")
        )
        .values_list("acceptor_id", flat=True)
        if aid
    }
    if not acceptor_ids:
        return 0

    owners = owner_user_ids(acceptor_ids)
    hauler_keys: set[tuple[str, int]] = set()
    for acceptor_id in acceptor_ids:
        user_id = owners.get(acceptor_id)
        if user_id:
            hauler_keys.add(("user", user_id))
        else:
            hauler_keys.add(("char", acceptor_id))
    return len(hauler_keys)


def _average_delivery_seconds(contracts, since) -> Optional[int]:
    """Mean (date_completed - date_issued) for finished contracts in the window."""
    pairs = (
        contracts.finished()
        .filter(
            date_completed__gte=since,
            date_issued__isnull=False,
            date_completed__isnull=False,
        )
        .values_list("date_issued", "date_completed")
    )

    durations = [
        (completed - issued).total_seconds()
        for issued, completed in pairs
        if issued is not None and completed is not None
    ]
    if not durations:
        return None
    return int(round(sum(durations) / len(durations)))


def compute_contracts_stats(user=None) -> FreightContractsStatsResponse:
    since = timezone.now() - timedelta(days=METRICS_WINDOW_DAYS)
    contracts = FreightContract.objects.visible_to(user)

    return FreightContractsStatsResponse(
        active_count=contracts.active().count(),
        average_delivery_seconds=_average_delivery_seconds(contracts, since),
        active_haulers_count=_active_haulers_count(contracts, since),
        window_days=METRICS_WINDOW_DAYS,
    )


@router.get(
    "/stats",
    auth=AuthLenient(),
    description=(
        "Aggregate freight metrics: active contract count (outstanding + "
        "in progress), average delivery time over the last "
        f"{METRICS_WINDOW_DAYS} days of finished contracts, and distinct "
        "active haulers in that window."
    ),
    response=FreightContractsStatsResponse,
)
def get_contracts_stats(request):
    return compute_contracts_stats(request.auth)
