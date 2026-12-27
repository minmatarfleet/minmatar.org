"""GET /results — what a set of finished fleets killed, lost and mined."""

from typing import List

from django.db.models import Count, Q

from authentication import AuthBearer
from feed.helpers.fleet_kills import stored_killmail_rows, summary_totals
from feed.models import FeedEventFleetLink

from fleets.endpoints.helpers import _fleet_authorized
from fleets.endpoints.schemas import EveFleetResultResponse
from fleets.helpers.mining import fleet_mining_totals
from fleets.helpers.visibility import (
    limited_to_own_groups,
    visible_fleets_q,
)
from fleets.models import (
    EveFleet,
    EveFleetInstance,
    EveFleetInstanceMember,
)
from groups.helpers.feature_access import (
    can_use_feature,
    feature_batch,
    fleet_audience_q,
)

PATH = "/results"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[EveFleetResultResponse]},
    "description": (
        "Per fleet: ISK and ships destroyed and lost, read from the stored "
        "fleet_kills cards only (never matching killmails live), its "
        "distinct characters and its mining totals. A fleet with none of "
        "these, or one the caller can't see, is left out. fleet_ids is a "
        "comma-separated list of up to 100 ids."
    ),
}

MAX_FLEETS = 100


def _viewable_fleets(request, fleets) -> list:
    """The fleets ``_fleet_authorized`` would allow. A pilot limited to their
    own groups is filtered in one query: the per-fleet check costs several
    queries for each fleet."""
    user = request.user
    if not limited_to_own_groups(user):
        return [f for f in fleets if _fleet_authorized(request, f)]
    own = Q(created_by_id=user.pk)
    audience = (
        fleet_audience_q(user)
        if can_use_feature(user, "fleets.view")
        else Q(pk__in=[])
    )
    if audience:  # an empty Q means every audience
        fleets = fleets.filter(audience | own)
    return list(fleets)


def get_fleet_results(request, fleet_ids: str = ""):
    ids = [
        int(part)
        for part in (p.strip() for p in fleet_ids.split(","))
        if part.isdigit()
    ][:MAX_FLEETS]
    if not ids:
        return []

    with feature_batch(request.user):
        # The fleets the list shows this viewer, members-only ones included.
        # A subquery, so the visibility joins can't repeat a fleet.
        seen = EveFleet.objects.filter(visible_fleets_q(request.user))
        fleets = _viewable_fleets(
            request,
            EveFleet.objects.filter(
                id__in=ids, pk__in=seen.values("pk")
            ).select_related(
                "audience",
                "host_group__tribe",
                "campaign__ally_fleet_audience",
            ),
        )
    fleet_of_instance = dict(
        EveFleetInstance.objects.filter(eve_fleet__in=fleets).values_list(
            "id", "eve_fleet_id"
        )
    )
    rows_by_fleet: dict[int, dict[int, dict]] = {}
    for link in FeedEventFleetLink.objects.filter(
        fleet_instance_id__in=fleet_of_instance.keys(),
        feed_event__rollup_code="fleet_kills",
    ).select_related("feed_event"):
        rows = rows_by_fleet.setdefault(
            fleet_of_instance[link.fleet_instance_id], {}
        )
        rows.update(stored_killmail_rows(link.feed_event))

    characters = dict(
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet__in=fleets
        )
        .values_list("eve_fleet_instance__eve_fleet_id")
        .annotate(Count("character_id", distinct=True))
        .order_by()
    )
    mining = fleet_mining_totals([fleet.id for fleet in fleets])

    return [
        EveFleetResultResponse(
            fleet_id=fleet.id,
            characters=characters.get(fleet.id, 0),
            mining=mining.get(fleet.id),
            **summary_totals(list(rows_by_fleet.get(fleet.id, {}).values())),
        )
        for fleet in fleets
        if fleet.id in rows_by_fleet
        or fleet.id in characters
        or fleet.id in mining
    ]
