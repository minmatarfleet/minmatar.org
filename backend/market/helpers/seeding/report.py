"""The live Market Report: what sold here in the last 30 full days."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta, timezone as dt_timezone
from statistics import median

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from app.cache import CachedRollup
from eveonline.models import EveLocation
from market.helpers.health_common import forge_baseline_by_type
from market.helpers.inferred_sales_monthly import ISK_EXPR
from market.helpers.pricing import get_volume_weighted_average_by_type_id
from market.helpers.seeding.advice import markup_pct
from market.models import EveMarketInferredSale

REPORT_DAYS = 30
TOP_ITEMS = 8
CACHE_SECONDS = 60 * 60
COMPUTE_LOCK_SECONDS = 120
# A day with fewer than this share of a usual day's checks is short of data.
MISSING_BELOW = 0.75

REPORT = CachedRollup(
    key="market:seeding_report:v1:{location_id}:{until}",
    ttl=CACHE_SECONDS,
    lock_key="market:seeding_report:computing:{location_id}",
    lock_ttl=COMPUTE_LOCK_SECONDS,
)

BUCKET_OTHER = "other"
# The monthly report's buckets (scripts/amamake_market_extract.mjs).
CATEGORY_BUCKETS = {
    "Ship": "ships",
    "Module": "modules",
    "Subsystem": "modules",
    "Charge": "charges",
    "Drone": "drones",
    "Fighter": "drones",
    "Implant": "implants",
    "Material": "materials",
    "Commodity": "materials",
    "Planetary Resources": "materials",
    "Planetary Commodities": "materials",
    "Asteroid": "materials",
    "Reaction Materials": "materials",
    "Colony Resources": "materials",
}
MATERIAL_GROUPS = frozenset(
    {"Harvestable Cloud", "Compressed Gas", "Colony Reagents"}
)
INJECTOR_GROUPS = frozenset({"Skill Injectors", "PLEX"})
# Skill Extractor, Multiple Pilot Training (and certificate), 30 day PLEX.
INJECTOR_TYPE_IDS = frozenset({40519, 63188, 34133, 29668})


def item_bucket(type_id: int, category: str, group: str) -> str:
    if group in INJECTOR_GROUPS or type_id in INJECTOR_TYPE_IDS:
        return "injectors"
    if category == "Module" and "rig" in group.lower():
        return "rigs"
    if group in MATERIAL_GROUPS:
        return "materials"
    return CATEGORY_BUCKETS.get(category, BUCKET_OTHER)


def _days(sales, start: datetime) -> list[dict]:
    """Each day's ISK, and whether we checked the market often enough.

    One check stamps all its sales with one time, so the number of
    different times in a day is how often the sync got through.
    """
    found = {
        row["day"]: row
        for row in sales.annotate(
            day=TruncDate("inferred_at", tzinfo=dt_timezone.utc)
        )
        .order_by()
        .values("day")
        .annotate(
            isk=Sum(ISK_EXPR), checks=Count("inferred_at", distinct=True)
        )
    }
    dates = [
        start.date() + timedelta(days=offset) for offset in range(REPORT_DAYS)
    ]
    checks = [found[day]["checks"] if day in found else 0 for day in dates]
    usual = median(checks)
    return [
        {
            "date": day.isoformat(),
            "isk": round(found[day]["isk"]) if day in found else 0,
            "missing_data": count < usual * MISSING_BELOW,
        }
        for day, count in zip(dates, checks)
    ]


def build_seeding_report(location: EveLocation, until: datetime) -> dict:
    start = until - timedelta(days=REPORT_DAYS)
    sales = EveMarketInferredSale.objects.filter(
        location=location, inferred_at__gte=start, inferred_at__lt=until
    )
    sold = list(
        sales.order_by()
        .values(
            "item_id",
            "item__name",
            "item__eve_group__name",
            "item__eve_group__eve_category__name",
        )
        .annotate(units=Sum("quantity"), isk=Sum(ISK_EXPR))
        .order_by("-isk", "item_id")
    )
    type_ids = [row["item_id"] for row in sold]
    jita = forge_baseline_by_type(type_ids)
    jita |= get_volume_weighted_average_by_type_id(type_ids, days=REPORT_DAYS)

    buckets = defaultdict(float)
    priced_isk = jita_isk = 0.0
    for row in sold:
        isk = float(row["isk"])
        buckets[
            item_bucket(
                row["item_id"],
                row["item__eve_group__eve_category__name"] or "",
                row["item__eve_group__name"] or "",
            )
        ] += isk
        price = jita.get(row["item_id"])
        if price:
            priced_isk += isk
            jita_isk += row["units"] * price
    return {
        "location_name": location.solar_system_name,
        "isk": round(sum(buckets.values())),
        "markup": markup_pct(priced_isk, jita_isk),
        "days": _days(sales, start),
        "by_type": [
            {"item_type": bucket, "isk": round(isk)}
            for bucket, isk in sorted(
                buckets.items(),
                key=lambda pair: (pair[0] == BUCKET_OTHER, -pair[1]),
            )
        ],
        "top_items": [
            {
                "type_id": row["item_id"],
                "item_name": row["item__name"],
                "isk": round(row["isk"]),
            }
            for row in sold[:TOP_ITEMS]
        ],
    }


def seeding_report(location: EveLocation) -> dict:
    today = timezone.now().astimezone(dt_timezone.utc).date()
    until = datetime.combine(today, time(), tzinfo=dt_timezone.utc)
    return REPORT.get_or_compute(
        lambda: build_seeding_report(location, until),
        location_id=location.location_id,
        until=today.isoformat(),
    )
