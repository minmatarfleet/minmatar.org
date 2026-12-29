"""GET /metrics — aggregate fleet stats for analytics."""

from datetime import timedelta
from typing import List, Optional

from django.db.models import Count, F, OuterRef, Q, Subquery
from django.utils import timezone
from ninja import Query

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveCorporation

from fleets.endpoints.helpers import (
    community_view_denied,
    is_strategic_fc,
    time_region,
)
from fleets.endpoints.schemas import EveFleetMetric
from fleets.helpers.visibility import (
    alliance_metric_fleets_q,
    limited_to_own_groups,
    visible_fleets_q,
)
from fleets.models import CAMPAIGN_FLEET_TYPES, EveFleet
from groups.helpers.feature_access import fleet_audience_q

PATH = "/metrics"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[EveFleetMetric], 403: ErrorResponse},
    "summary": "Get fleet metrics",
    "description": (
        "Alliance fleets of the last year, or just fleet_id, or just the "
        "fleet_ids of them. characters "
        "counts the distinct characters tracked in the fleet across every "
        "instance; members counts member rows, so a character tracked in "
        "two instances counts twice there."
    ),
}


def get_fleet_metrics(
    request,
    fleet_id: Optional[int] = None,
    fleet_ids: Optional[List[int]] = Query(None),
):
    """All fleets of the last year, or just the ones named (same filters).

    Counting a year of attendance is the slow part, so a page that shows a
    few fleets asks for those.
    """
    denied = community_view_denied(getattr(request, "user", None))
    if denied:
        return denied
    metrics = []
    one_year_ago = timezone.now() - timedelta(days=365)
    # Members-only tribe group fleets and allied FCs' fleets are not
    # alliance fleets.
    fleets = EveFleet.objects.filter(
        alliance_metric_fleets_q(), start_time__gte=one_year_ago
    )
    # Associates don't learn of fleets outside their own groups.
    user = getattr(request, "user", None)  # None: called without a request
    if limited_to_own_groups(user):
        # A subquery, so the visibility joins can't inflate the counts below.
        seen = EveFleet.objects.filter(visible_fleets_q(user))
        fleets = fleets.filter(pk__in=seen.values("pk"))
    # Only fleets whose audience includes the viewer, as the fleet list does.
    if user is not None and not is_strategic_fc(user):
        audience_q = fleet_audience_q(user)
        if audience_q:  # an empty Q means every audience
            fleets = fleets.filter(audience_q | Q(created_by_id=user.pk))
    if fleet_id is not None:
        fleets = fleets.filter(id=fleet_id)
    # Left out, a direct call (no request parsing) has Ninja's Query marker.
    if isinstance(fleet_ids, list):
        fleets = fleets.filter(id__in=fleet_ids)
    fleets = (
        fleets.exclude(type__in=CAMPAIGN_FLEET_TYPES)
        .annotate(instances=Count("evefleetinstance"))
        .annotate(members=Count("evefleetinstance__evefleetinstancemember"))
        .annotate(
            characters=Count(
                "evefleetinstance__evefleetinstancemember__character_id",
                distinct=True,
            )
        )
        .annotate(
            location_name=F("location__location_name"),
        )
        .annotate(
            fc_corporation_id=F(
                "created_by__eveplayer__primary_character__corporation_id"
            )
        )
        .annotate(
            fc_corp_name=Subquery(
                EveCorporation.objects.filter(
                    corporation_id=OuterRef(
                        "created_by__eveplayer__primary_character__corporation_id"
                    )
                ).values("name")[:1]
            )
        )
        .annotate(audience_name=F("audience__name"))
    )
    for fleet in fleets:
        fc_corp_name = fleet.fc_corp_name if fleet.fc_corp_name else ""
        corp_id = fleet.fc_corporation_id
        corp_id_out = int(corp_id) if corp_id is not None else None
        corp_name_out = fc_corp_name if fc_corp_name else None
        metric = EveFleetMetric(
            fleet_id=fleet.id,
            members=fleet.members,
            characters=fleet.characters,
            time_region=time_region(fleet.start_time),
            location_name=fleet.location_name if fleet.location_name else "",
            status=fleet.status,
            fc_corp_name=fc_corp_name,
            corporation_id=corp_id_out,
            corporation_name=corp_name_out,
            audience_name=fleet.audience_name if fleet.audience_name else "",
        )
        metrics.append(metric)
    return 200, metrics
