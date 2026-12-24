"""What share of a fitted ship SRP pays for.

The typical value of a ship is the average zKillboard value of our losses of
it in 180 days, or the price of our own fit when we lost too few for a steady
number. A task stores it on the program; pages only divide by it.
"""

import logging
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from eveuniverse.models import EveType

from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from fittings.eft import item_quantities
from fittings.models import EveFitting
from industry.helpers.cost_breakdown import jita_sell_prices_by_type_id
from intel.capitals.zkill import (
    ZkillRejected,
    ZkillThrottled,
    ZkillUnavailable,
    fetch_page,
)
from srp.models import ShipReimbursementProgram

logger = logging.getLogger(__name__)

LOSS_WINDOW = timedelta(days=180)
# Under this many losses one odd fit moves the average too far.
MIN_LOSSES = 3
REFRESH_AFTER = timedelta(days=7)
# zKillboard is down, not the ship odd: the next run tries again.
MAX_UNAVAILABLE_IN_A_ROW = 3


def covered_percent(amount: int, typical_value: int | None) -> int | None:
    """The share of a ship SRP pays, to the nearest 5 and at most 100."""
    if not amount or not typical_value:
        return None
    return min(100, max(5, 5 * round(amount / typical_value * 20)))


def loss_values(eve_type_id: int) -> list[float]:
    """What our latest losses of a ship were worth, up to 200 of them."""
    since = timezone.now() - LOSS_WINDOW
    values = []
    for mail in fetch_page(
        f"losses/allianceID/{MINMATAR_FLEET_ALLIANCE_ID}"
        f"/shipTypeID/{eve_type_id}"
    ):
        lost_at = parse_datetime(mail.get("killmail_time") or "")
        value = (mail.get("zkb") or {}).get("totalValue")
        if lost_at and lost_at >= since and value:
            values.append(value)
    return values


def fit_price(eve_type_id: int) -> int | None:
    """The Jita price of our newest fit of a ship, or None when a part of it
    has no price."""
    fitting = (
        EveFitting.objects.filter(ship_id=eve_type_id).order_by("-id").first()
    )
    if fitting is None:
        return None
    return _eft_price(fitting.eft_format)


def _eft_price(eft_format: str) -> int | None:
    quantities = item_quantities(eft_format)
    type_ids = dict(
        EveType.objects.filter(name__in=quantities).values_list("name", "id")
    )
    prices = jita_sell_prices_by_type_id(list(type_ids.values()))
    total = 0
    for name, quantity in quantities.items():
        price = prices.get(type_ids.get(name))
        if not price:
            return None
        total += price * quantity
    return total or None


def value_of(eve_type_id: int) -> int | None:
    """What a fitted ship is worth when we lose one."""
    values = loss_values(eve_type_id)
    average = int(sum(values) / len(values)) if values else None
    if len(values) >= MIN_LOSSES:
        return average
    return fit_price(eve_type_id) or average


def refresh_typical_values() -> int:
    """Work out the ships that are new or a week old. Returns how many.

    zKillboard is asked once per ship, one request at a time. A ship it
    doesn't answer for keeps its last value and is tried in the next run.
    """
    due = ShipReimbursementProgram.objects.filter(
        Q(typical_value_at__isnull=True)
        | Q(typical_value_at__lt=timezone.now() - REFRESH_AFTER)
    ).order_by("id")
    updated = unavailable = 0
    for program in due:
        try:
            value = value_of(program.eve_type_id)
        except ZkillThrottled:
            logger.warning("zKillboard is limiting us; SRP values wait")
            break
        except (ZkillUnavailable, ZkillRejected) as error:
            logger.warning(
                "No zKillboard losses for type %s: %r",
                program.eve_type_id,
                error,
            )
            unavailable += 1
            if unavailable >= MAX_UNAVAILABLE_IN_A_ROW:
                break
            continue
        except Exception:  # pylint: disable=broad-exception-caught
            # One ship's fit or price must not keep the others waiting.
            logger.exception(
                "Could not value type %s for SRP", program.eve_type_id
            )
            continue
        unavailable = 0
        ShipReimbursementProgram.objects.filter(pk=program.pk).update(
            # With nothing to go on now, the last value is the best one.
            typical_value=value or program.typical_value,
            typical_value_at=timezone.now(),
        )
        updated += 1
    return updated
