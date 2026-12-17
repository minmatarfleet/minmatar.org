"""Which alliances and corporations count as "ours".

There are three legitimate scopes; pick one explicitly at each call site.

- Member alliances: FL33T and the Associates (BUILD). Membership, managed
  corporation pages, corp refresh tasks. Fixed IDs from eveonline.constants,
  so an in-game rename or an extra EveAlliance row never changes them.
- Alliance corporations: FL33T only. Alliance health and officer access use
  this without the holding corporation (HOLDING_CORPORATION_TICKER).
- Tracked alliances: every EveAlliance row. Admins add these rows to say
  "sync this alliance"; EveCorporation.alliance is only set for them. Use it
  for syncing and for "our pilots" data sweeps (structures, assets, losses).
"""

import logging

from eveonline.client import EsiClient
from eveonline.constants import (
    FL33T_MEMBER_ALLIANCE_IDS,
    HOLDING_CORPORATION_TICKER,
    MINMATAR_FLEET_ALLIANCE_ID,
)
from eveonline.models import EveAlliance, EveCorporation

logger = logging.getLogger(__name__)


def member_alliance_ids() -> frozenset[int]:
    """FL33T + BUILD alliance IDs."""
    return FL33T_MEMBER_ALLIANCE_IDS


def tracked_alliance_ids() -> set[int]:
    """Alliance IDs of every EveAlliance row (the alliances we sync)."""
    return set(EveAlliance.objects.values_list("alliance_id", flat=True))


def member_corporations():
    """Corporations in FL33T or BUILD."""
    return EveCorporation.objects.filter(
        alliance__alliance_id__in=FL33T_MEMBER_ALLIANCE_IDS
    )


def alliance_corporations(*, include_holding_corporation: bool = True):
    """Corporations in FL33T, optionally without the holding corporation."""
    corporations = EveCorporation.objects.filter(
        alliance__alliance_id=MINMATAR_FLEET_ALLIANCE_ID
    )
    if not include_holding_corporation:
        corporations = corporations.exclude(ticker=HOLDING_CORPORATION_TICKER)
    return corporations


def refresh_alliance_executors() -> int:
    """Store each member alliance's executor corporation from ESI.

    One public ESI call per member alliance. On an ESI error the stored
    value is kept; returns how many alliances were refreshed."""
    refreshed = 0
    for alliance in EveAlliance.objects.filter(
        alliance_id__in=FL33T_MEMBER_ALLIANCE_IDS
    ):
        response = EsiClient(None).get_alliance(alliance.alliance_id)
        if not response.success():
            logger.warning(
                "ESI error %s getting the executor of alliance %s",
                response.response_code,
                alliance.alliance_id,
            )
            continue
        executor = (response.results() or {}).get("executor_corporation_id")
        EveAlliance.objects.filter(pk=alliance.pk).update(
            executor_corporation_id=executor
        )
        refreshed += 1
    return refreshed


def executor_corporations():
    """The executor corporations of FL33T and BUILD, as last read from ESI.

    An alliance whose executor isn't known yet has none: nobody is its
    executor until the daily refresh has run."""
    ids = EveAlliance.objects.filter(
        alliance_id__in=FL33T_MEMBER_ALLIANCE_IDS,
        executor_corporation_id__isnull=False,
    ).values_list("executor_corporation_id", flat=True)
    return member_corporations().filter(corporation_id__in=list(ids))
