"""Celery tasks for industry: jobs sync and cost-index cache."""

import logging

from app.celery import app
from eveonline.helpers.characters.update import update_character_industry_jobs
from eveonline.models import EveCharacter

from industry.helpers.contract_associations import (
    reconcile_associations_for_character,
    reconcile_open_order_contract_associations,
)
from industry.helpers.cost_indices import sync_industry_system_cost_indices
from industry.helpers.invention_sde import refresh_if_new
from industry.helpers.loyalty_store import (
    ensure_loyalty_store_offers_for_product,
    sync_loyalty_store_offers,
)
from industry.helpers.lp_purchase_discord import (
    finish_ticket,
    open_ticket,
    post_update,
)
from industry.helpers.lp_store_offer_economics_rebuild import (
    rebuild_lp_store_offer_economics,
)
from industry.helpers.notifications import (
    emit_order_created,
    emit_order_jobs_for_created_job_ids,
)
from industry.helpers.order_profit_breakdown import (
    can_refresh_order_profit_breakdown,
    refresh_order_profit_breakdown,
)
from industry.helpers.reaction_profit import rebuild_reaction_snapshots
from industry.helpers.saved_plans import follow_plans
from industry.models import (
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointMarketOrderClaim,
    IndustryOrder,
    IndustryOrderItemAssignment,
)

logger = logging.getLogger(__name__)


@app.task()
def close_lp_buyback_discord_thread_task(thread_id: int) -> None:
    """Archive an LP buyback Discord thread by id."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_discord import close_lp_buyback_thread_id

    close_lp_buyback_thread_id(thread_id)


@app.task()
def notify_lp_buyback_order_created_task(order_id: int) -> None:
    """Create Discord forum thread for a new LP buyback order (off request)."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_discord import notify_order_created

    try:
        order = IndustryLoyaltyPointMarketOrder.objects.select_related(
            "loyalty_point", "created_by"
        ).get(pk=order_id)
    except IndustryLoyaltyPointMarketOrder.DoesNotExist:
        logger.warning(
            "LP buyback order %s not found for Discord create notify", order_id
        )
        return
    try:
        notify_order_created(order)
    except Exception:
        logger.exception(
            "Failed Discord create notify for LP buyback order %s", order_id
        )
        raise


@app.task()
def notify_lp_buyback_order_claimed_task(
    order_id: int, claim_id: int | None = None
) -> None:
    """Post Discord claim update for an LP buyback order (off request)."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_discord import notify_order_claimed

    try:
        order = IndustryLoyaltyPointMarketOrder.objects.select_related(
            "loyalty_point", "created_by", "claimed_by"
        ).get(pk=order_id)
    except IndustryLoyaltyPointMarketOrder.DoesNotExist:
        logger.warning(
            "LP buyback order %s not found for Discord claim notify", order_id
        )
        return
    claim = None
    if claim_id is not None:
        claim = (
            IndustryLoyaltyPointMarketOrderClaim.objects.select_related(
                "claimed_by"
            )
            .filter(pk=claim_id, order_id=order_id)
            .first()
        )
    try:
        notify_order_claimed(order, claim=claim)
    except Exception:
        logger.exception(
            "Failed Discord claim notify for LP buyback order %s", order_id
        )
        raise


@app.task()
def notify_lp_buyback_order_status_changed_task(order_id: int) -> None:
    """Post Discord status update for an LP buyback order (off request)."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_discord import notify_order_status_changed

    try:
        order = IndustryLoyaltyPointMarketOrder.objects.select_related(
            "loyalty_point", "created_by", "claimed_by"
        ).get(pk=order_id)
    except IndustryLoyaltyPointMarketOrder.DoesNotExist:
        logger.warning(
            "LP buyback order %s not found for Discord status notify", order_id
        )
        return
    try:
        notify_order_status_changed(order)
    except Exception:
        logger.exception(
            "Failed Discord status notify for LP buyback order %s", order_id
        )
        raise


@app.task()
def repost_missing_lp_buyback_awaiting_lp_task(order_id: int) -> None:
    """One-off: post an Awaiting LP update a claim lost before commit."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_discord import repost_missing_awaiting_lp

    repost_missing_awaiting_lp(order_id)


@app.task()
def notify_lp_buyback_order_claims_released_task(
    order_id: int, released_by_user_id: int, released_amount: int
) -> None:
    """Post Discord claims-released update (off request)."""
    # pylint: disable=import-outside-toplevel
    from django.contrib.auth import get_user_model

    from industry.helpers.lp_buyback_discord import (
        notify_order_claims_released,
    )

    try:
        order = IndustryLoyaltyPointMarketOrder.objects.select_related(
            "loyalty_point", "created_by", "claimed_by"
        ).get(pk=order_id)
    except IndustryLoyaltyPointMarketOrder.DoesNotExist:
        logger.warning(
            "LP buyback order %s not found for Discord release notify",
            order_id,
        )
        return
    user_model = get_user_model()
    try:
        released_by = user_model.objects.get(pk=released_by_user_id)
    except user_model.DoesNotExist:
        logger.warning(
            "User %s not found for LP buyback release notify (order %s)",
            released_by_user_id,
            order_id,
        )
        return
    try:
        notify_order_claims_released(
            order,
            released_by=released_by,
            released_amount=released_amount,
        )
    except Exception:
        logger.exception(
            "Failed Discord release notify for LP buyback order %s", order_id
        )
        raise


@app.task()
def notify_lp_buyback_order_cancelled_task(
    order_id: int,
    cancelled_by_user_id: int | None = None,
    reason: str = "",
) -> None:
    """Post the cancel notice in the order thread, then archive it."""
    # pylint: disable=import-outside-toplevel
    from django.contrib.auth import get_user_model

    from industry.helpers.lp_buyback_discord import notify_order_cancelled

    order = (
        IndustryLoyaltyPointMarketOrder.objects.select_related(
            "loyalty_point", "created_by", "claimed_by"
        )
        .prefetch_related("claims__claimed_by")
        .filter(pk=order_id)
        .first()
    )
    if order is None:
        logger.warning(
            "LP buyback order %s not found for Discord cancel notify", order_id
        )
        return
    cancelled_by = None
    if cancelled_by_user_id is not None:
        cancelled_by = (
            get_user_model().objects.filter(pk=cancelled_by_user_id).first()
        )
    try:
        notify_order_cancelled(order, cancelled_by=cancelled_by, reason=reason)
    except Exception:
        logger.exception(
            "Failed Discord cancel notify for LP buyback order %s", order_id
        )
        raise


@app.task()
def resolve_lp_corporation_ids_task(names: list[str]) -> dict:
    """Cache ESI ids for LP destination corporations (their logos)."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_corporation_ids import resolve_from_esi

    return resolve_from_esi(names)


@app.task()
def sweep_lp_buyback_orders_task() -> dict:
    """Hourly: mirror threads to orders, remind stalled pilots, auto-cancel."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.lp_buyback_sweep import sweep_lp_buyback_orders

    return sweep_lp_buyback_orders()


@app.task()
def compute_order_profit_breakdown_task(order_id: int) -> bool:
    """
    Compute and store the order profit/price snapshot off the request thread.

    Refresh is allowed while the order is open, or once when no snapshot
    exists yet (including fulfilled orders that never got one).
    """
    try:
        order = IndustryOrder.objects.get(pk=order_id)
    except IndustryOrder.DoesNotExist:
        logger.warning(
            "Order %s not found for profit breakdown compute", order_id
        )
        return False
    if not can_refresh_order_profit_breakdown(order):
        return False
    try:
        refresh_order_profit_breakdown(order)
        return True
    except Exception:
        logger.exception(
            "Failed to store profit breakdown for order %s", order_id
        )
        return False


@app.task()
def emit_order_created_notification(
    order_id: int, creator_user_id: int | None = None
) -> int:
    """
    Fan-out industry.order.created off the request/admin thread.

    Safe to call again after tribe_groups are assigned — idempotency keys
    skip users already notified for this order.
    """
    try:
        order = IndustryOrder.objects.select_related("character").get(
            pk=order_id
        )
    except IndustryOrder.DoesNotExist:
        logger.warning("Order %s not found for created notification", order_id)
        return 0
    try:
        deliveries = emit_order_created(order, creator_user_id=creator_user_id)
        return len(deliveries)
    except Exception:
        logger.exception(
            "Failed to emit new-order notification for order %s", order_id
        )
        raise


@app.task()
def emit_order_job_notifications_for_jobs(created_job_ids: list[int]) -> int:
    """Fan-out from character update / job sync when new ESI jobs are created."""
    try:
        return emit_order_jobs_for_created_job_ids(created_job_ids or [])
    except Exception:
        logger.exception(
            "Failed to emit order-job notifications for jobs %s",
            created_job_ids,
        )
        raise


# Fanned out every 4 hours; one queued copy per character.
@app.task(expires=2 * 60 * 60, cooldown=60 * 60)
def sync_industry_jobs_for_character(character_id: int) -> None:
    """Fetch and store industry jobs for a single character from ESI (EveCharacterIndustryJob)."""
    try:
        created_job_ids = update_character_industry_jobs(character_id)[1]
    except Exception as e:
        logger.exception(
            "Failed to sync industry jobs for character %s: %s",
            character_id,
            e,
        )
        return

    emit_order_jobs_for_created_job_ids(created_job_ids)


@app.task()
def sync_industry_jobs_for_order_assignees() -> None:
    """
    For every character assigned to part of an industry order, sync industry
    jobs for that character and all their related characters (same user).
    Runs every 4 hours via Celery beat.

    In scheduled character-sync mode this returns early: the scheduler keeps
    assignees with undelivered work on open orders on a 1-hour jobs interval
    (eveonline.character_sync).
    """
    # pylint: disable=import-outside-toplevel
    from eveonline import character_sync

    if character_sync.sync_mode() == character_sync.MODE_SCHEDULED:
        return
    # Distinct character PKs that have at least one assignment
    assigned_character_pks = set(
        IndustryOrderItemAssignment.objects.values_list(
            "character_id", flat=True
        ).distinct()
    )

    assigned_rows = EveCharacter.objects.filter(
        pk__in=assigned_character_pks
    ).values_list("user_id", "character_id")

    character_ids = set()
    user_ids = {user_id for user_id, _ in assigned_rows if user_id}
    for _, character_id in assigned_rows:
        character_ids.add(character_id)

    if user_ids:
        character_ids.update(
            EveCharacter.objects.filter(user_id__in=user_ids).values_list(
                "character_id", flat=True
            )
        )

    for character_id in character_ids:
        sync_industry_jobs_for_character.delay(character_id)

    logger.info(
        "Scheduled industry job sync for %s character(s) (order assignees and related)",
        len(character_ids),
    )


@app.task()
def sync_industry_system_cost_indices_task() -> int:
    """
    Refresh cached ESI industry cost indices for all solar systems.

    Hourly via Celery beat so planner requests read the DB instead of ESI.
    """
    try:
        return sync_industry_system_cost_indices()
    except Exception:
        logger.exception("Failed to sync industry system cost indices")
        raise


@app.task()
def sync_loyalty_store_offers_task() -> int:
    """
    Refresh cached loyalty-store offers (full ESI catalog).

    Periodic via Celery beat; also admin action / product-save / planner miss.
    Rebuilds economics snapshot afterwards from local price data.
    """
    try:
        count = sync_loyalty_store_offers()
        rebuild_lp_store_offer_economics_task.delay()
        return count
    except Exception:
        logger.exception("Failed to sync loyalty store offers")
        raise


@app.task()
def rebuild_lp_store_offer_economics_task() -> int:
    """
    Rebuild LP store offer economics snapshot from local caches (no ESI).

    Hourly Celery beat; also after ESI offer sync.
    """
    try:
        return rebuild_lp_store_offer_economics()
    except Exception:
        logger.exception("Failed to rebuild LP store offer economics")
        raise


@app.task(expires=60 * 60, exclusive=30 * 60)
def rebuild_reaction_snapshots_task() -> int:
    """
    Hourly: price every reaction formula at each alliance refinery from the
    local caches (no ESI) for the reactions tracker.
    """
    return rebuild_reaction_snapshots()


@app.task()
def ensure_loyalty_store_offers_for_product_task(product_id: int) -> int:
    """Ensure LP store offers exist after a navy IndustryProduct is saved."""
    try:
        return ensure_loyalty_store_offers_for_product(int(product_id))
    except Exception:
        logger.exception(
            "Failed to ensure loyalty store offers for product %s",
            product_id,
        )
        raise


@app.task()
def reconcile_industry_contract_associations_task() -> int:
    """
    Score and upsert soft links between open industry orders and ESI contracts.

    Periodic via Celery beat. Does not mark assignments delivered.
    """
    try:
        return reconcile_open_order_contract_associations(fetch_items=True)
    except Exception:
        logger.exception("Failed to reconcile industry contract associations")
        raise


@app.task()
def reconcile_industry_contract_associations_for_character_task(
    character_id: int,
) -> int:
    """Reconcile associations for open orders owned by this ESI character_id."""
    try:
        return reconcile_associations_for_character(
            int(character_id), fetch_items=True
        )
    except Exception:
        logger.exception(
            "Failed to reconcile industry contract associations for character %s",
            character_id,
        )
        raise


@app.task()
def refresh_product_insights_task() -> int:
    """Recompute the cached supply chain insights for every product."""
    # Imported here: the helper queues this task on a cache miss.
    from industry.helpers.product_insights import (  # pylint: disable=import-outside-toplevel
        refresh_product_insights,
    )

    return refresh_product_insights()


@app.task(exclusive=10 * 60)
def refresh_build_ideas_task() -> int:
    """Hourly: the ships the build planner opens on, with their profit."""
    # Imported here: the helper queues this task on a cache miss.
    from industry.helpers.build_ideas import (  # pylint: disable=import-outside-toplevel
        refresh_build_ideas,
    )

    return refresh_build_ideas()


@app.task(exclusive=10 * 60)
def follow_build_plans_task() -> int:
    """Every 10 minutes: tell pilots whose build plan has jobs ready."""
    return follow_plans()


@app.task(exclusive=60 * 60, cooldown=60 * 60)
def refresh_invention_data_task():
    """Daily: reload invention recipes and decryptors when CCP ships a new SDE."""
    return refresh_if_new()


@app.task(bind=True, max_retries=3, exclusive=5 * 60)
def open_lp_purchase_ticket_task(self, purchase_id: int):
    """Open the help ticket of an order to buy LP. A retry carries on where
    the last try stopped."""
    try:
        open_ticket(purchase_id)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Could not open the ticket of LP order %s", purchase_id
        )
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=15 * 2**self.request.retries)


@app.task(bind=True, max_retries=3)
def update_lp_purchase_ticket_task(
    self, purchase_id: int, event: str, posted: bool = False
):
    """Post what happened in the ticket, then close it when it is over.
    ``posted`` keeps a retry from saying it twice."""
    try:
        if not posted:
            post_update(purchase_id, event)
            posted = True
        finish_ticket(purchase_id)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Could not update the ticket of LP order %s", purchase_id
        )
        if self.request.retries < self.max_retries:
            raise self.retry(
                exc=exc,
                args=(purchase_id, event, posted),
                countdown=15 * 2**self.request.retries,
            )
