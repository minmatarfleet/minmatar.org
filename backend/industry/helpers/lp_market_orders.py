"""Service for LP buyback market orders (create / claim / transition / Discord)."""

from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from industry.helpers.lp_ledger import (
    LpLedgerError,
    post_sell_order_completion_ledger,
)
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointMarketOrderClaim,
)

OPEN = IndustryLoyaltyPointMarketOrder.Status.OPEN
CLAIMED = IndustryLoyaltyPointMarketOrder.Status.CLAIMED
AWAITING_LP = IndustryLoyaltyPointMarketOrder.Status.AWAITING_LP
AWAITING_ISK = IndustryLoyaltyPointMarketOrder.Status.AWAITING_ISK
COMPLETED = IndustryLoyaltyPointMarketOrder.Status.COMPLETED
CANCELLED = IndustryLoyaltyPointMarketOrder.Status.CANCELLED

STANDARD = IndustryLoyaltyPointMarketOrder.Tier.STANDARD
EXPRESS = IndustryLoyaltyPointMarketOrder.Tier.EXPRESS
# Express orders promise settlement within this window of posting.
EXPRESS_SLA = timedelta(hours=24)

ACTIVE_STATUSES = (OPEN, CLAIMED, AWAITING_LP, AWAITING_ISK)
TERMINAL_STATUSES = (COMPLETED, CANCELLED)
# Statuses where one named pilot owes the next step (reminders apply).
STALLABLE_STATUSES = (CLAIMED, AWAITING_LP, AWAITING_ISK)
# Before LP moves, a stalled order can be cancelled safely. After LP is
# sent (awaiting_isk) cancelling would strand the seller, so only remind.
PRE_LP_STATUSES = (CLAIMED, AWAITING_LP)

# Maximum LP quantity for sell orders; buy orders have no quantity cap.
MAX_SELL_LP = 2_500_000
# Sell orders must be posted in whole multiples of this many LP.
SELL_LP_INCREMENT = 100_000
# Active sell orders one pilot may have at a time, across all currencies, so
# one seller can't stack maximum-size orders and crowd out the rest.
MAX_ACTIVE_SELL_ORDERS_PER_PILOT = 1

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    OPEN: frozenset({CLAIMED, CANCELLED}),
    CLAIMED: frozenset({AWAITING_LP, CANCELLED}),
    AWAITING_LP: frozenset({AWAITING_ISK, CANCELLED}),
    AWAITING_ISK: frozenset({COMPLETED, CANCELLED}),
}


class LpMarketOrderError(ValueError):
    """Invalid LP market order mutation."""


def tier_isk_per_lp(currency: IndustryLoyaltyPoint, tier: str) -> int:
    """Published ISK/LP for a tier; raises when express is switched off."""
    if tier == EXPRESS:
        if not currency.express_isk_per_lp:
            raise LpMarketOrderError(
                f"Express orders are not available for {currency.name}."
            )
        return currency.express_isk_per_lp
    return currency.default_isk_per_lp


def express_due_at(order: IndustryLoyaltyPointMarketOrder) -> datetime | None:
    """SLA deadline for express orders; cancelled orders carry no SLA."""
    if order.tier != EXPRESS or order.status == CANCELLED:
        return None
    return order.created_at + EXPRESS_SLA


def format_lp_quantity(quantity: int) -> str:
    """Human LP amount for titles (e.g. 2.5M, 850K)."""
    qty = int(quantity)
    if qty >= 1_000_000:
        value = qty / 1_000_000
        text = f"{value:.1f}".rstrip("0").rstrip(".")
        return f"{text}M"
    if qty >= 1_000:
        value = qty / 1_000
        text = f"{value:.1f}".rstrip("0").rstrip(".")
        return f"{text}K"
    return f"{qty:,}"


def currency_short_name(name: str) -> str:
    mapping = {
        "Tribal Liberation Force": "TLIB",
        "24th Imperial Crusade": "24th",
        "State Protectorate": "State",
        "Federal Defense Union": "FDU",
    }
    return mapping.get(name, name[:12])


def pilot_sell_price(currency: IndustryLoyaltyPoint, tier: str) -> int:
    """ISK/LP a pilot gets who sells now. Raises when we aren't buying."""
    isk_per_lp = tier_isk_per_lp(currency, tier)
    if not isk_per_lp:
        raise LpMarketOrderError("We aren't buying this LP right now.")
    return isk_per_lp


def check_sell_quantity(currency: IndustryLoyaltyPoint, quantity: int) -> None:
    """Raise when we don't take a sell order of this size, or none at all."""
    if not currency.allow_sell:
        raise LpMarketOrderError(
            f"Sell orders are currently disabled for {currency.name}."
        )
    if quantity > MAX_SELL_LP:
        raise LpMarketOrderError(
            f"Sell orders cannot exceed {MAX_SELL_LP:,} LP."
        )
    if quantity % SELL_LP_INCREMENT != 0:
        raise LpMarketOrderError(
            "Sell orders must be in increments of "
            f"{SELL_LP_INCREMENT:,} LP."
        )


def check_active_sell_limit(created_by) -> None:
    """Refuse a new sell order while the pilot has one still in progress.

    Orders already over the limit are left alone; the pilot just can't post
    another until they finish or cancel.
    """
    active = IndustryLoyaltyPointMarketOrder.objects.filter(
        created_by=created_by,
        side=IndustryLoyaltyPointMarketOrder.Side.SELL,
        status__in=ACTIVE_STATUSES,
    ).count()
    if active >= MAX_ACTIVE_SELL_ORDERS_PER_PILOT:
        raise LpMarketOrderError(
            "You already have a sell order in progress. You can post "
            "another once it's paid or cancelled."
        )


def create_order(
    *,
    currency: IndustryLoyaltyPoint,
    side: str,
    quantity: int,
    isk_per_lp: int,
    created_by,
    notes: str = "",
    destination_character_name: str = "",
    tier: str = STANDARD,
    seller=None,
    seller_corporation: tuple[int, str] | None = None,
) -> IndustryLoyaltyPointMarketOrder:
    quantity = int(quantity)
    if tier not in (STANDARD, EXPRESS):
        raise LpMarketOrderError("tier must be 'standard' or 'express'.")
    if tier == EXPRESS:
        tier_isk_per_lp(currency, tier)
    if quantity <= 0:
        raise LpMarketOrderError("quantity must be a positive integer.")
    if side == IndustryLoyaltyPointMarketOrder.Side.SELL:
        check_sell_quantity(currency, quantity)
    if (
        side == IndustryLoyaltyPointMarketOrder.Side.BUY
        and not currency.allow_buy
    ):
        raise LpMarketOrderError(
            f"Buy orders are currently disabled for {currency.name}."
        )
    destination = (destination_character_name or "").strip()
    if side == IndustryLoyaltyPointMarketOrder.Side.BUY and not destination:
        raise LpMarketOrderError(
            "destination_character_name is required for buy orders."
        )

    with transaction.atomic():
        if side == IndustryLoyaltyPointMarketOrder.Side.SELL:
            # Lock the pilot's user row so two posts at the same moment can't
            # both pass the count.
            get_user_model().objects.select_for_update().filter(
                pk=created_by.pk
            ).first()
            check_active_sell_limit(created_by)
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=currency,
            side=side,
            quantity=quantity,
            isk_per_lp=isk_per_lp,
            tier=tier,
            status=OPEN,
            created_by=created_by,
            destination_character_name=destination,
            notes=notes,
            seller_character_id=seller.character_id if seller else None,
            seller_character_name=seller.character_name if seller else "",
            seller_corporation_id=(
                seller_corporation[0] if seller_corporation else None
            ),
            seller_corporation_name=(
                seller_corporation[1] if seller_corporation else ""
            ),
        )
    order.loyalty_point = currency
    order.created_by = created_by
    # Discord off-request so gunicorn cannot abort on Discord retries.
    # pylint: disable=import-outside-toplevel
    from industry.tasks import notify_lp_buyback_order_created_task

    notify_lp_buyback_order_created_task.delay(order.pk)
    return order


def claimed_quantity(order: IndustryLoyaltyPointMarketOrder) -> int:
    """Sum of claim amounts for an order (uses prefetch cache when present)."""
    cache = getattr(order, "_prefetched_objects_cache", None)
    if cache is not None and "claims" in cache:
        return int(sum(claim.amount for claim in order.claims.all()))
    total = order.claims.aggregate(total=Sum("amount"))["total"]
    return int(total or 0)


def remaining_quantity(order: IndustryLoyaltyPointMarketOrder) -> int:
    return max(0, int(order.quantity) - claimed_quantity(order))


def _resolve_claim_amount(amount: int | None, remaining: int) -> int:
    if amount is None:
        return remaining
    claim_amount = int(amount)
    if claim_amount <= 0:
        raise LpMarketOrderError("amount must be a positive integer.")
    if claim_amount > remaining:
        raise LpMarketOrderError(
            f"amount exceeds remaining unclaimed quantity ({remaining:,})."
        )
    return claim_amount


def _apply_sell_claim_destination(
    order: IndustryLoyaltyPointMarketOrder,
    dest_character: str,
    dest_corporation: str,
) -> None:
    """Copy sell-claim LP destination onto the order."""
    if order.side != IndustryLoyaltyPointMarketOrder.Side.SELL:
        return
    if dest_character:
        order.destination_character_name = dest_character
    elif dest_corporation and not order.destination_character_name:
        order.destination_character_name = dest_corporation


@transaction.atomic
def claim_order(
    order: IndustryLoyaltyPointMarketOrder,
    user,
    *,
    amount: int | None = None,
    destination_character_name: str = "",
    destination_corporation_name: str = "",
) -> IndustryLoyaltyPointMarketOrder:
    locked = (
        IndustryLoyaltyPointMarketOrder.objects.select_for_update()
        .select_related("loyalty_point", "created_by", "claimed_by")
        .get(pk=order.pk)
    )
    if locked.status != OPEN:
        raise LpMarketOrderError("Only open orders can be claimed.")

    already_claimed = claimed_quantity(locked)
    remaining = int(locked.quantity) - already_claimed
    if remaining <= 0:
        raise LpMarketOrderError("Order is already fully claimed.")

    claim_amount = _resolve_claim_amount(amount, remaining)
    dest_character = (destination_character_name or "").strip()
    dest_corporation = (destination_corporation_name or "").strip()
    if not dest_character and not dest_corporation:
        raise LpMarketOrderError(
            "destination is required when claiming an order."
        )

    claim = IndustryLoyaltyPointMarketOrderClaim.objects.create(
        order=locked,
        amount=claim_amount,
        destination_character_name=dest_character,
        destination_corporation_name=dest_corporation,
        claimed_by=user,
    )

    if locked.claimed_by_id is None:
        locked.claimed_by = user

    # Sell claims set LP destination on the order. Buy claims store ISK
    # payout on the claim only — order.destination is already the LP dest.
    _apply_sell_claim_destination(locked, dest_character, dest_corporation)

    fully_claimed = already_claimed + claim_amount >= int(locked.quantity)
    if fully_claimed:
        locked.status = (
            AWAITING_LP if locked.destination_character_name else CLAIMED
        )
    locked.save()

    # pylint: disable=import-outside-toplevel
    from industry.tasks import (
        notify_lp_buyback_order_claimed_task,
        notify_lp_buyback_order_status_changed_task,
    )

    # Queue after commit: a worker that reads the order before the claim
    # commits sees it still open and posts nothing in the thread.
    order_id, claim_id = locked.pk, claim.pk
    if locked.status == AWAITING_LP:
        transaction.on_commit(
            lambda: notify_lp_buyback_order_status_changed_task.delay(order_id)
        )
    else:
        transaction.on_commit(
            lambda: notify_lp_buyback_order_claimed_task.delay(
                order_id, claim_id
            )
        )
    return locked


RELEASEABLE_STATUSES = frozenset({OPEN, CLAIMED, AWAITING_LP})


@transaction.atomic
def release_order_claims(
    order: IndustryLoyaltyPointMarketOrder,
    user,
    *,
    release_all: bool = False,
) -> IndustryLoyaltyPointMarketOrder:
    """Remove claims and reopen the order before LP is marked received.

    Claimers can drop their own claims; managers can clear every claim.
    After awaiting_isk (LP already moved), release is not allowed.
    """
    locked = (
        IndustryLoyaltyPointMarketOrder.objects.select_for_update()
        .select_related("loyalty_point", "created_by", "claimed_by")
        .prefetch_related("claims")
        .get(pk=order.pk)
    )
    if locked.status not in RELEASEABLE_STATUSES:
        raise LpMarketOrderError(
            f"Cannot release claims while status is {locked.status}."
        )

    claims = list(locked.claims.all())
    if not claims:
        raise LpMarketOrderError("Order has no claims to release.")

    if release_all:
        to_delete = claims
    else:
        to_delete = [c for c in claims if c.claimed_by_id == user.pk]
        if not to_delete:
            raise LpMarketOrderError("You have no claims on this order.")

    released_amount = sum(int(c.amount) for c in to_delete)
    delete_ids = [c.pk for c in to_delete]
    IndustryLoyaltyPointMarketOrderClaim.objects.filter(
        pk__in=delete_ids
    ).delete()

    remaining_claims = [c for c in claims if c.pk not in delete_ids]
    if remaining_claims:
        locked.status = OPEN
        first = remaining_claims[0]
        locked.claimed_by = first.claimed_by
        if locked.side == IndustryLoyaltyPointMarketOrder.Side.SELL:
            locked.destination_character_name = (
                first.destination_character_name
                or first.destination_corporation_name
                or ""
            )
    else:
        locked.status = OPEN
        locked.claimed_by = None
        locked.destination_character_name = ""

    locked.save()

    # pylint: disable=import-outside-toplevel
    from industry.tasks import notify_lp_buyback_order_claims_released_task

    order_id, user_id = locked.pk, user.pk
    transaction.on_commit(
        lambda: notify_lp_buyback_order_claims_released_task.delay(
            order_id, user_id, released_amount
        )
    )
    return locked


def transition_order(
    order: IndustryLoyaltyPointMarketOrder,
    new_status: str,
    *,
    destination_character_name: str | None = None,
    actor=None,
    reason: str = "",
) -> IndustryLoyaltyPointMarketOrder:
    with transaction.atomic():
        locked = (
            IndustryLoyaltyPointMarketOrder.objects.select_for_update()
            .select_related("loyalty_point", "created_by", "claimed_by")
            .get(pk=order.pk)
        )
        if new_status == locked.status:
            return locked

        allowed = ALLOWED_TRANSITIONS.get(locked.status, frozenset())
        if new_status not in allowed:
            raise LpMarketOrderError(
                f"Cannot transition from {locked.status} to {new_status}."
            )

        if new_status == AWAITING_LP:
            dest = (
                destination_character_name
                if destination_character_name is not None
                else locked.destination_character_name
            )
            if not dest or not str(dest).strip():
                raise LpMarketOrderError(
                    "destination_character_name is required when awaiting LP."
                )
            locked.destination_character_name = str(dest).strip()
        elif destination_character_name is not None:
            locked.destination_character_name = str(
                destination_character_name
            ).strip()

        previous = locked.status
        locked.status = new_status
        if new_status == CANCELLED:
            locked.set_cancel_notice(
                cancelled_by_id=actor.pk if actor is not None else None,
                reason=reason,
            )
        if new_status == COMPLETED:
            locked.completed_at = timezone.now()
            if locked.side == IndustryLoyaltyPointMarketOrder.Side.SELL:
                try:
                    post_sell_order_completion_ledger(locked)
                except LpLedgerError as exc:
                    raise LpMarketOrderError(str(exc)) from exc
        locked.save()
        status_changed = previous != locked.status

    # Notify after commit via Celery so Discord sleep/archive never blocks
    # the request worker (and so Discord work is not rolled back).
    if status_changed:
        # pylint: disable=import-outside-toplevel
        from industry.tasks import notify_lp_buyback_order_status_changed_task

        notify_lp_buyback_order_status_changed_task.delay(locked.pk)
    return locked


def auto_cancel_stalled_order(
    order_id: int,
    *,
    stalled_before,
    reason: str,
) -> bool:
    """Cancel an order its own poster has left stalled before LP moved.

    Re-checks under lock so a pilot pressing **LP sent** while the sweep runs
    is never cancelled after LP has moved.
    """
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_discord import poster_is_stalling

    with transaction.atomic():
        # Lock only the order row; poster_is_stalling() loads the users.
        locked = (
            IndustryLoyaltyPointMarketOrder.objects.select_for_update()
            .filter(
                pk=order_id,
                status__in=PRE_LP_STATUSES,
                status_changed_at__lte=stalled_before,
            )
            .first()
        )
        if locked is None or not poster_is_stalling(locked):
            return False
        locked.status = CANCELLED
        locked.set_cancel_notice(reason=reason)
        locked.save()
    return True


def update_order_notes(
    order: IndustryLoyaltyPointMarketOrder, notes: str
) -> IndustryLoyaltyPointMarketOrder:
    order.notes = notes.strip()
    order.save(update_fields=["notes", "updated_at"])
    return order


def update_destination(
    order: IndustryLoyaltyPointMarketOrder, destination_character_name: str
) -> IndustryLoyaltyPointMarketOrder:
    order.destination_character_name = destination_character_name.strip()
    order.save(update_fields=["destination_character_name", "updated_at"])
    return order


ACTION_LP_SENT = "lp_sent"
ACTION_ISK_SENT = "isk_sent"


def expected_ack_user(order: IndustryLoyaltyPointMarketOrder, action: str):
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_discord import isk_payer, lp_sender

    if action == ACTION_LP_SENT:
        return lp_sender(order)
    if action == ACTION_ISK_SENT:
        return isk_payer(order)
    raise LpMarketOrderError(f"Unknown ack action: {action}")


def discord_ack_order(
    order: IndustryLoyaltyPointMarketOrder,
    *,
    action: str,
) -> IndustryLoyaltyPointMarketOrder:
    action = (action or "").strip().lower()
    if action == ACTION_LP_SENT:
        if order.status != AWAITING_LP:
            raise LpMarketOrderError(
                f"Cannot ack LP sent while status is {order.status}."
            )
        return transition_order(order, AWAITING_ISK)
    if action == ACTION_ISK_SENT:
        if order.status != AWAITING_ISK:
            raise LpMarketOrderError(
                f"Cannot ack ISK sent while status is {order.status}."
            )
        return transition_order(order, COMPLETED)
    raise LpMarketOrderError(f"Unknown ack action: {action}")
