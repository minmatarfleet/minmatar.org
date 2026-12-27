"""What each supply chain product moves, for its page and for the list.

How much ISK it moves and how (``product_moves``), who builds it, what uses
it, where to mine it and what is for sale. The numbers scan industry jobs,
contracts and market history, so they are computed for every product in one
Celery pass and served from the cache; a request only reads the cache and, on
a miss, queues a refresh. Open orders are read live (``open_needs``): a claim
has to show at once.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone as dt_timezone

from django.db.models import Count, Sum
from django.utils import timezone

from app.cache import CachedRollup
from eveonline.helpers.characters.identity import (
    owner_user_ids,
    primary_refs_for_users,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterIndustryJob,
    EveCorporationIndustryJob,
)
from eveuniverse.models import EveIndustryActivityProduct
from industry.helpers.product_kinds import (
    COMPONENTS,
    MATERIALS,
    SHIPS,
    product_tab_and_kind,
)
from industry.helpers.product_moves import (
    Moves,
    add_builds,
    add_buyback,
    add_contracts,
    add_market_sales,
    add_orders,
    ore_sources,
    window_start,
)
from industry.models import IndustryOrderItem, IndustryProduct
from market.helpers.pricing import get_history_averages_by_type_id
from market.models import EveMarketContractItem, EveMarketItemOrder

logger = logging.getLogger(__name__)

INSIGHTS_TTL_SECONDS = 6 * 60 * 60
REFRESH_LOCK_SECONDS = 10 * 60
# v5: ISK moved, in place of losses, hangars and orders.
_INSIGHTS_KEY = "industry_product_insights:v5:{product_id}"
_LIST_KEY = "industry_products_moved:v1"
_LOCK_KEY = "industry_product_insights:refreshing"

WEEKS = 13
# More than this many builders is no longer a list anyone reads.
MAX_BUILDERS = 100

FINISHED_JOB_STATUSES = ("delivered", "ready")
RUNNING_JOB_STATUSES = ("active", "paused")

MANUFACTURING = 1
REACTION = 11
# ESI calls a reaction job 9; the blueprint data calls it 11.
JOB_ACTIVITIES = {MANUFACTURING: MANUFACTURING, 9: REACTION, 11: REACTION}


def _week_start(moment: datetime) -> datetime:
    day = moment.astimezone(dt_timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return day - timedelta(days=day.weekday())


class _Weeks:
    """Monday-aligned weekly buckets covering the last WEEKS weeks."""

    def __init__(self, now: datetime):
        last = _week_start(now)
        self.starts = [
            last - timedelta(weeks=i) for i in range(WEEKS - 1, -1, -1)
        ]
        self.first = self.starts[0]

    def index(self, moment: datetime) -> int | None:
        if moment is None or moment < self.first:
            return None
        i = (_week_start(moment) - self.first).days // 7
        return i if 0 <= i < WEEKS else None


def _primary_by_character(character_ids) -> dict[int, tuple[int, str]]:
    """character_id -> (primary character_id, primary name), for known pilots."""
    names = dict(
        EveCharacter.objects.filter(
            character_id__in=character_ids
        ).values_list("character_id", "character_name")
    )
    owners = owner_user_ids(names)
    primaries = primary_refs_for_users(owners.values())
    return {
        cid: primaries.get(owners.get(cid)) or (cid, name or "")
        for cid, name in names.items()
    }


def _finished_jobs(first: datetime, now: datetime) -> list[tuple]:
    """(blueprint, activity, runs, end, installer) of the jobs that ended.

    A job still marked active after its end only waits to be delivered.
    """
    jobs = []
    for model in (EveCharacterIndustryJob, EveCorporationIndustryJob):
        jobs.extend(
            (blueprint, JOB_ACTIVITIES[activity], runs, end, installer)
            for blueprint, activity, runs, end, installer in (
                model.objects.filter(
                    activity_id__in=JOB_ACTIVITIES,
                    status__in=FINISHED_JOB_STATUSES + RUNNING_JOB_STATUSES,
                    end_date__gte=first,
                )
                .exclude(status__in=RUNNING_JOB_STATUSES, end_date__gt=now)
                .values_list(
                    "blueprint_type_id",
                    "activity_id",
                    "runs",
                    "end_date",
                    "installer_id",
                )
            )
        )
    return jobs


def _builders(type_ids, jobs, since) -> dict[int, list[dict]]:
    """type id -> who built it in the window, alts under their main."""
    outputs = defaultdict(list)
    for (
        blueprint,
        activity,
        tid,
        per_run,
    ) in EveIndustryActivityProduct.objects.filter(
        product_eve_type_id__in=type_ids,
        activity_id__in=(MANUFACTURING, REACTION),
    ).values_list(
        "eve_type_id", "activity_id", "product_eve_type_id", "quantity"
    ):
        outputs[blueprint, activity].append((tid, per_run or 1))
    ours = [
        job for job in jobs if job[3] >= since and (job[0], job[1]) in outputs
    ]
    primaries = _primary_by_character({job[4] for job in ours})
    rows = defaultdict(dict)
    for blueprint, activity, runs, _, installer in ours:
        pid, name = primaries.get(installer, (installer, ""))
        for tid, per_run in outputs[blueprint, activity]:
            row = rows[tid].setdefault(
                pid, {"character_id": pid, "character_name": name, "units": 0}
            )
            row["units"] += runs * per_run
    return {
        tid: sorted(
            pilots.values(),
            key=lambda row: (-row["units"], row["character_name"]),
        )[:MAX_BUILDERS]
        for tid, pilots in rows.items()
    }


def _for_sale(moves: Moves) -> dict[int, dict]:
    """What is listed now. Only ships count contracts: a component in one is
    mostly fitted to a ship."""
    sale = {
        tid: {
            "market_units": 0,
            "lowest_price": None,
            "contracts": 0 if tab == SHIPS else None,
        }
        for tid, tab in moves.tabs.items()
    }
    for tid, units, price in EveMarketItemOrder.objects.filter(
        item_id__in=list(sale), is_buy_order=False
    ).values_list("item_id", "quantity", "price"):
        row = sale[tid]
        row["market_units"] += units
        if row["lowest_price"] is None or price < row["lowest_price"]:
            row["lowest_price"] = float(price)
    for tid, count in (
        EveMarketContractItem.objects.filter(
            type_id__in=moves.type_ids(SHIPS),
            is_included=True,
            contract__status="outstanding",
        )
        .order_by()
        .values_list("type_id")
        .annotate(count=Count("contract_id", distinct=True))
    ):
        sale[tid]["contracts"] = count
    return sale


def compute_product_insights(now: datetime | None = None) -> dict[int, dict]:
    """Insights for every industry product, keyed by product id."""
    now = now or timezone.now()
    products = list(
        IndustryProduct.objects.select_related("eve_type__eve_group")
    )
    kinds = {p.eve_type_id: product_tab_and_kind(p.eve_type) for p in products}
    moves = Moves(
        tabs={tid: tab for tid, (tab, _) in kinds.items()},
        prices=get_history_averages_by_type_id(list(kinds)),
        weeks=_Weeks(now),
        since=window_start(now),
    )
    jobs = _finished_jobs(moves.first, now)
    add_market_sales(moves)
    add_contracts(moves)
    add_orders(moves)
    used_in = add_builds(moves, [job[:4] for job in jobs])
    add_buyback(moves)
    builders = _builders(
        moves.type_ids(SHIPS, COMPONENTS), jobs, window_start(now)
    )
    sources = ore_sources(moves.type_ids(MATERIALS))
    for_sale = _for_sale(moves)

    product_ids = {p.eve_type_id: p.pk for p in products}
    for rows in used_in.values():
        for row in rows:
            row["product_id"] = product_ids.get(row["type_id"])
    return {
        p.pk: {
            "generated_at": now,
            "type_id": p.eve_type_id,
            "name": p.eve_type.name,
            "tab": kinds[p.eve_type_id][0],
            "kind": kinds[p.eve_type_id][1],
            "moved": moves.summary(p.eve_type_id),
            "weekly": moves.weekly(p.eve_type_id),
            "builders": builders.get(p.eve_type_id, []),
            "used_in": used_in.get(p.eve_type_id, []),
            "mined_from": sources.get(p.eve_type_id, []),
            "for_sale": for_sale[p.eve_type_id],
        }
        for p in products
    }


def open_needs(type_id: int) -> list[dict]:
    """Open order lines for a type that still need a builder, soonest first."""
    needs = []
    for item in (
        IndustryOrderItem.objects.filter(
            eve_type_id=type_id, order__fulfilled_at__isnull=True
        )
        .select_related("order__location")
        .annotate(claimed=Sum("assignments__quantity"))
        .order_by("order__needed_by", "order_id")
    ):
        units = item.quantity - (item.claimed or 0)
        if units > 0:
            location = item.order.location
            needs.append(
                {
                    "order_id": item.order_id,
                    "units": units,
                    "needed_by": item.order.needed_by,
                    "system_name": (
                        location.solar_system_name if location else ""
                    ),
                }
            )
    return needs


def refresh_product_insights() -> int:
    insights = compute_product_insights()
    for product_id, data in insights.items():
        INSIGHTS.store(data, release=False, product_id=product_id)
    MOVED.store(
        [
            {
                "id": product_id,
                "type_id": data["type_id"],
                "name": data["name"],
                "tab": data["tab"],
                "kind": data["kind"],
                "moved": data["moved"],
            }
            for product_id, data in insights.items()
        ],
        release=False,
    )
    # One lock covers the whole pass.
    INSIGHTS.release()
    return len(insights)


def product_insights(product_id: int) -> dict | None:
    """Cached insights, or None after queueing a refresh. Never computes inline."""
    return INSIGHTS.get_or_queue(product_id=product_id)


def products_moved() -> list[dict] | None:
    """What every product moves, or None after queueing a refresh."""
    return MOVED.get_or_queue()


def _queue_refresh(**_params) -> None:
    # Imported here: the task module imports this helper.
    from industry.tasks import (  # pylint: disable=import-outside-toplevel
        refresh_product_insights_task,
    )

    refresh_product_insights_task.delay()


def _rollup(key: str) -> CachedRollup:
    return CachedRollup(
        key=key,
        ttl=INSIGHTS_TTL_SECONDS,
        # One pass refreshes every product, so one lock covers them all.
        lock_key=_LOCK_KEY,
        lock_ttl=REFRESH_LOCK_SECONDS,
        enqueue=_queue_refresh,
    )


INSIGHTS = _rollup(_INSIGHTS_KEY)
MOVED = _rollup(_LIST_KEY)
