"""Freight discount codes: whether one applies, and what it takes off.

The calculator, the contract's reward check and the Express test all go
through here. See ``docs/freight/pricing.md``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from datetime import timezone as dt_timezone
from typing import Optional

from django.utils import timezone

from freight.models import FreightDiscountCode, FreightDiscountCodeEvent

CODE_PATTERN = re.compile(r"[A-Z0-9]{4,20}")
# Words the contract description already means something by.
RESERVED_CODES = frozenset({"EXPRESS", "URGENT"})
_WORDS = re.compile(r"[A-Za-z0-9]+")

# Why a code gives nothing; "" when it applies.
UNKNOWN = "unknown"
ALLIANCE = "alliance"
DISABLED = "disabled"
EXPIRED = "expired"
WRONG_ROUTE = "wrong_route"
# Not looked up: the caller has tried too many codes (discount_rate_limit).
RATE_LIMITED = "rate_limited"

Action = FreightDiscountCodeEvent.Action


@dataclass
class QuoteDiscount:
    """What a typed code does to one haul."""

    code: str
    error: str = ""
    percent: int = 0
    amount: int = 0
    # Only when it applies or has expired: nothing else about a code is told.
    last_day: Optional[date] = None
    row: Optional[FreightDiscountCode] = None


def normalize(text: str | None) -> str:
    return (text or "").strip().upper()


def eve_date(when: datetime) -> date:
    return when.astimezone(dt_timezone.utc).date()


def discount_isk(reward: int, percent: int) -> int:
    return int(reward) * int(percent) // 100


def _state_at(row, when: datetime) -> tuple[bool, date]:
    """Whether the code was on, and its last day, at ``when``.

    The first change after ``when`` says what was there before it.
    """
    active, last_day = row.active, row.last_day
    later = [event for event in row.events.all() if event.created_at > when]
    for event in later:
        if event.action in (Action.ENABLED, Action.DISABLED):
            active = event.action == Action.DISABLED
            break
    for event in later:
        if event.action == Action.LAST_DAY and event.old_last_day:
            last_day = event.old_last_day
            break
    return active, last_day


def _covers(row, origin_location_id: int, destination_location_id: int):
    return row.all_routes or any(
        route.origin_location_id == origin_location_id
        and route.destination_location_id == destination_location_id
        for route in row.routes.all()
    )


def _codes():
    return FreightDiscountCode.objects.prefetch_related("routes", "events")


def check_code(
    text: str,
    origin_location_id: int,
    destination_location_id: int,
    *,
    alliance: bool = False,
    at: Optional[datetime] = None,
) -> QuoteDiscount:
    """Whether ``text`` takes anything off this lane at ``at`` (or now).

    ``amount`` is left at 0: the quote fills it from its own reward.
    """
    code = normalize(text)
    result = QuoteDiscount(code=code[:20])
    row = None
    if CODE_PATTERN.fullmatch(code):
        row = _codes().filter(code=code).first()
    if row is None or (at is not None and at < row.created_at):
        result.error = UNKNOWN
        return result
    result.row = row
    if alliance:
        result.error = ALLIANCE
        return result
    when = at or timezone.now()
    active, last_day = _state_at(row, when)
    if not active:
        result.error = DISABLED
    elif eve_date(when) > last_day:
        result.error = EXPIRED
        result.last_day = last_day
    elif not _covers(row, origin_location_id, destination_location_id):
        result.error = WRONG_ROUTE
    else:
        result.percent = row.percent
        result.last_day = last_day
    return result


def contract_discount(contract) -> Optional[QuoteDiscount]:
    """The code in a contract's description, judged when it was issued.

    The first word that is a code the contract can use, else the first
    that is a code at all. None: no code in the description.
    """
    words = [normalize(word) for word in _WORDS.findall(contract.title or "")]
    words = [word for word in words if CODE_PATTERN.fullmatch(word)]
    if not words:
        return None
    known = set(
        FreightDiscountCode.objects.filter(code__in=words).values_list(
            "code", flat=True
        )
    )
    first = None
    for word in words:
        if word not in known:
            continue
        found = check_code(
            word,
            int(contract.start_location_id or 0),
            int(contract.end_location_id or 0),
            at=contract.date_issued,
        )
        if not found.error:
            return found
        first = first or found
    return first
