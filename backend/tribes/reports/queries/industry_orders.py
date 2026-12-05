"""Industry order assignment reports (committed vs delivered)."""

from collections import defaultdict
from decimal import Decimal

from eveonline.models import EveCharacter
from eveonline.helpers.characters.identity import primary_refs_for_users
from industry.helpers.order_profit_breakdown import (
    stored_profit_per_unit_by_type,
)
from industry.helpers.orders_character_statistics import (
    assignment_delivery_at,
    assignment_unit_price,
)
from industry.models import IndustryOrderItemAssignment
from tribes.reports.queries.common import period_window
from tribes.reports.roster import roster_character_pks, roster_user_ids
from tribes.reports.types import PeriodBounds, ReportScope

COLUMNS = [
    "primary_character",
    "committed_units",
    "delivered_units",
    "committed_estimate",
    "delivered_estimate",
    "committed_profit",
    "delivered_profit",
]


def run_industry_orders_report(
    tribe_group, period: PeriodBounds, scope: ReportScope, params
):
    char_pks = roster_character_pks(tribe_group)
    user_ids = roster_user_ids(tribe_group)
    if not char_pks:
        return [], _empty_totals(), COLUMNS

    period_start_dt, period_end_dt = period_window(period)

    assignments = IndustryOrderItemAssignment.objects.filter(
        character_id__in=char_pks,
        order_item__order__tribe_groups=tribe_group,
    ).select_related("order_item", "order_item__order", "character")

    committed: dict[int, dict] = defaultdict(_metric_dict)
    delivered: dict[int, dict] = defaultdict(_metric_dict)
    profit_by_order: dict[int, dict[int, int] | None] = {}

    for a in assignments:
        uid = a.character.user_id if a.character else None
        if not uid:
            continue
        order = a.order_item.order
        unit_price = assignment_unit_price(a)
        if order.pk not in profit_by_order:
            profit_by_order[order.pk] = stored_profit_per_unit_by_type(order)
        unit_profit = _dec(
            (profit_by_order[order.pk] or {}).get(a.order_item.eve_type_id)
        )
        qty = Decimal(a.quantity)

        if order.fulfilled_at is None:
            _add(committed[uid], qty, unit_price, unit_profit)

        fulfilled_at = assignment_delivery_at(a)
        if fulfilled_at and period_start_dt <= fulfilled_at <= period_end_dt:
            _add(delivered[uid], qty, unit_price, unit_profit)

    names = _primary_names(user_ids)
    rows = []
    for uid in user_ids:
        c = committed[uid]
        d = delivered[uid]
        rows.append(
            {
                "primary_character": names.get(uid, ""),
                "committed_units": int(c["units"]),
                "delivered_units": int(d["units"]),
                "committed_estimate": float(c["estimate"]),
                "delivered_estimate": float(d["estimate"]),
                "committed_profit": float(c["profit"]),
                "delivered_profit": float(d["profit"]),
            }
        )
    rows.sort(key=lambda r: r["delivered_profit"], reverse=True)

    totals = {
        "committed_units": sum(r["committed_units"] for r in rows),
        "delivered_units": sum(r["delivered_units"] for r in rows),
        "delivered_profit": sum(r["delivered_profit"] for r in rows),
        "delivered_estimate": sum(r["delivered_estimate"] for r in rows),
    }
    return rows, totals, COLUMNS


def _metric_dict():
    return {"units": Decimal(0), "estimate": Decimal(0), "profit": Decimal(0)}


def _add(bucket, qty, unit_price, unit_profit):
    bucket["units"] += qty
    bucket["estimate"] += qty * unit_price
    bucket["profit"] += qty * unit_profit


def _dec(val):
    return Decimal(val or 0)


def _empty_totals():
    return {
        "committed_units": 0,
        "delivered_units": 0,
        "delivered_profit": 0.0,
        "delivered_estimate": 0.0,
    }


def _primary_names(user_ids) -> dict[int, str]:
    """User id -> main's name, or their first character's when they have
    no main. Two queries for the whole roster."""
    names = {
        user_id: name
        for user_id, (_, name) in primary_refs_for_users(user_ids).items()
    }
    missing = [uid for uid in user_ids if uid not in names]
    # Oldest character first, so the first one seen per user is kept.
    for user_id, name in (
        EveCharacter.objects.filter(user_id__in=missing)
        .order_by("pk")
        .values_list("user_id", "character_name")
    ):
        names.setdefault(user_id, name or "")
    return names
