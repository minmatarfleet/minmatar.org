"""Create and settle buyback purchase orders."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from eveuniverse.models import EveType

from buyback.discord_tasks import (
    notify_buyback_contract_up_task,
    notify_buyback_purchase_created_task,
    notify_buyback_purchase_status_changed_task,
)
from buyback.helpers.purchase_fill import PurchaseFill, fill_purchase
from buyback.helpers.remaining import remaining_sale_quantities
from buyback.helpers.sell_pricing import contract_total_isk, line_total
from buyback.models import (
    BuybackLedgerEntry,
    BuybackPurchaseOrder,
    BuybackPurchaseOrderLine,
    EveBuybackSettings,
)
from discord.forum_threads import discord_thread_url
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter, EveCorporation


class PurchaseOrderError(Exception):
    """Buyer-facing purchase order failure."""


# Pending orders hold hangar stock until they are completed or cancelled, so
# one pilot may hold only a few at a time.
MAX_PENDING_ORDERS_PER_USER = 3


def _clear_stall(order: BuybackPurchaseOrder) -> None:
    """Start the reminder clock over. A step change is progress."""
    order.settlement_changed_at = timezone.now()
    order.stalled_reminder_at = None


def _lock_hangar_sales() -> None:
    """Serialize hangar sales so concurrent places cannot oversell."""
    settings = EveBuybackSettings.load()
    EveBuybackSettings.objects.select_for_update().get(pk=settings.pk)
    list(
        BuybackPurchaseOrder.objects.select_for_update()
        .filter(status=BuybackPurchaseOrder.Status.PENDING)
        .order_by("pk")
    )


def serialize_fill(fill: PurchaseFill) -> dict:
    return {
        "picks": [
            {
                "type_id": pick.type_id,
                "name": pick.name,
                "quantity": pick.quantity,
                "fill_source": pick.fill_source,
                "unit_price": pick.unit_price,
                "line_total": pick.line_total,
            }
            for pick in fill.picks
        ],
        "shortfalls": [
            {
                "type_id": row.type_id,
                "name": row.name,
                "quantity": row.quantity,
            }
            for row in fill.shortfalls
        ],
        "unresolved_names": fill.unresolved_names,
        "janice_tsv": fill.janice_tsv,
        "shortfall_tsv": fill.shortfall_tsv,
        "contract_total": fill.contract_total,
        "refine_rate": fill.refine_rate,
        "refine_rate_source": fill.refine_rate_source,
        "facility_key": fill.facility_key,
        "facility_name": fill.facility_name,
        "sell_price_basis": fill.sell_price_basis,
        "sell_markup": fill.sell_markup,
    }


def janice_tsv_for_order(order: BuybackPurchaseOrder) -> str:
    return "\r\n".join(
        f"{line.name}\t{line.quantity}" for line in order.lines.all()
    )


def serialize_order(order: BuybackPurchaseOrder) -> dict:
    lines = list(order.lines.all())
    return {
        "id": order.pk,
        "status": order.status,
        "source": order.source,
        "created_by_user_id": order.created_by_id,
        "character_id": order.character_id,
        "character_name": order.character_name,
        "contract_total": order.contract_total,
        "sell_price_basis": order.sell_price_basis,
        "sell_markup": float(order.sell_markup),
        "janice_tsv": janice_tsv_for_order(order),
        "created_at": order.created_at.isoformat(),
        "completed_at": (
            order.completed_at.isoformat() if order.completed_at else None
        ),
        "discord_thread_id": order.discord_thread_id,
        "discord_thread_url": discord_thread_url(order.discord_thread_id),
        "lines": [
            {
                "type_id": line.eve_type_id,
                "name": line.name,
                "quantity": line.quantity,
                "unit_price": float(line.unit_price),
                "line_total": float(line.line_total),
                "fill_source": line.fill_source,
            }
            for line in lines
        ],
    }


def _match_entity_ids(order: BuybackPurchaseOrder) -> set[int]:
    """Characters and corps that count as this thread maker for outbound matching."""
    ids: set[int] = set()
    if order.character_id:
        ids.add(int(order.character_id))
    user_id = order.created_by_id
    if not user_id:
        return ids
    characters = list(
        EveCharacter.objects.filter(user_id=user_id).values_list(
            "character_id", "corporation_id"
        )
    )
    for character_id, corporation_id in characters:
        ids.add(int(character_id))
        if corporation_id:
            ids.add(int(corporation_id))
    ids.update(
        int(corporation_id)
        for corporation_id in EveCorporation.objects.filter(
            ceo__user_id=user_id
        ).values_list("corporation_id", flat=True)
        if corporation_id
    )
    return ids


def pending_order_entity_ids() -> set[int]:
    """Characters and corps any pending purchase could be contracted to:
    ``_match_entity_ids`` over all of them, in three queries."""
    pending = list(
        BuybackPurchaseOrder.objects.filter(
            status=BuybackPurchaseOrder.Status.PENDING
        ).values_list("character_id", "created_by_id")
    )
    user_ids = {user_id for _, user_id in pending}
    ids = {character_id for character_id, _ in pending}
    for pair in EveCharacter.objects.filter(user_id__in=user_ids).values_list(
        "character_id", "corporation_id"
    ):
        ids.update(pair)
    ids.update(
        EveCorporation.objects.filter(ceo__user_id__in=user_ids).values_list(
            "corporation_id", flat=True
        )
    )
    ids.discard(None)
    return ids


def _sold_by_type_since(entity_ids: set[int], since) -> dict[int, int]:
    if not entity_ids:
        return {}
    rows = (
        BuybackLedgerEntry.objects.not_returned()
        .filter(
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            counterparty_id__in=entity_ids,
            occurred_at__gte=since,
        )
        .values("eve_type_id")
        .annotate(total=Sum("quantity"))
    )
    return {
        int(row["eve_type_id"]): int(row["total"] or 0)
        for row in rows
        if int(row["total"] or 0) > 0
    }


def _claimed_qty(
    allocated: dict[tuple[int, int], int],
    entity_ids: set[int],
    type_id: int,
) -> int:
    if not entity_ids:
        return 0
    return max(
        (allocated.get((entity_id, type_id), 0) for entity_id in entity_ids),
        default=0,
    )


def _allocate_order_lines(
    order: BuybackPurchaseOrder,
    allocated: dict[tuple[int, int], int],
) -> None:
    entity_ids = _match_entity_ids(order)
    if not entity_ids:
        return
    for line in order.lines.all():
        for entity_id in entity_ids:
            key = (entity_id, line.eve_type_id)
            allocated[key] = allocated.get(key, 0) + int(line.quantity)


def _allocated_before_order(
    order: BuybackPurchaseOrder,
) -> dict[tuple[int, int], int]:
    allocated: dict[tuple[int, int], int] = {}
    entity_ids = _match_entity_ids(order)
    if not entity_ids:
        return allocated
    earlier = (
        BuybackPurchaseOrder.objects.filter(
            status=BuybackPurchaseOrder.Status.PENDING,
        )
        .filter(
            Q(created_at__lt=order.created_at)
            | Q(created_at=order.created_at, pk__lt=order.pk)
        )
        .prefetch_related("lines")
        .order_by("created_at", "pk")
    )
    for earlier_order in earlier:
        if _match_entity_ids(earlier_order) & entity_ids:
            _allocate_order_lines(earlier_order, allocated)
    return allocated


def _outbound_cover_for_order(
    order: BuybackPurchaseOrder,
    allocated: dict[tuple[int, int], int],
) -> dict[int, int]:
    entity_ids = _match_entity_ids(order)
    if not entity_ids:
        return {}
    sold = _sold_by_type_since(entity_ids, order.created_at)
    cover: dict[int, int] = {}
    for line in order.lines.all():
        claimed = _claimed_qty(allocated, entity_ids, line.eve_type_id)
        available = sold.get(line.eve_type_id, 0) - claimed
        cover[line.eve_type_id] = max(available, 0)
    return cover


def _outbound_available_for_order(
    order: BuybackPurchaseOrder,
    allocated: dict[tuple[int, int], int],
) -> bool:
    entity_ids = _match_entity_ids(order)
    if not entity_ids:
        return False
    cover = _outbound_cover_for_order(order, allocated)
    for line in order.lines.all():
        if cover.get(line.eve_type_id, 0) < line.quantity:
            return False
    return True


def _apply_outbound_fill(
    order: BuybackPurchaseOrder, cover: dict[int, int]
) -> None:
    remaining = dict(cover)
    totals = []
    for line in list(order.lines.all()):
        available = remaining.get(line.eve_type_id, 0)
        shipped = min(int(line.quantity), available)
        remaining[line.eve_type_id] = available - shipped
        if shipped <= 0:
            line.delete()
            continue
        if shipped != line.quantity:
            line.quantity = shipped
            line.line_total = line_total(line.unit_price, shipped)
            line.save(update_fields=["quantity", "line_total"])
        totals.append(line.line_total)
    order.contract_total = contract_total_isk(totals)
    order.save(update_fields=["contract_total", "updated_at"])


def _order_character(order_character: EveCharacter | None, user):
    if order_character is not None:
        return order_character.character_id, order_character.character_name
    primary = user_primary_character(user)
    if primary is None:
        return None, ""
    return primary.character_id, primary.character_name


def _check_pending_purchases(user) -> None:
    """Raise when this pilot already has as many as they may."""
    if (
        BuybackPurchaseOrder.objects.filter(
            created_by=user, status=BuybackPurchaseOrder.Status.PENDING
        ).count()
        >= MAX_PENDING_ORDERS_PER_USER
    ):
        raise PurchaseOrderError(
            "You already have "
            f"{MAX_PENDING_ORDERS_PER_USER} pending purchases. "
            "Finish or cancel one first."
        )


def _check_fill(fill: PurchaseFill) -> None:
    """Raise unless this fill can be ordered now."""
    if not fill.picks:
        raise PurchaseOrderError("Buyback has nothing that matches that list.")
    if any(pick.unit_price is None for pick in fill.picks):
        raise PurchaseOrderError(
            "Could not price every hangar line. Try again later."
        )
    if fill.contract_total <= 0:
        raise PurchaseOrderError("Contract total must be positive.")

    remaining = remaining_sale_quantities()
    for pick in fill.picks:
        if remaining.get(pick.type_id, 0) < pick.quantity:
            raise PurchaseOrderError(
                "That stock is no longer available. Refresh and try again."
            )


def price_purchase(
    user,
    paste: str,
    *,
    character: EveCharacter | None = None,
    facility_key: str | None = None,
    use_reprocessing_implants: bool = False,
) -> PurchaseFill:
    """What this pilot would order now, or raise why they can't."""
    _check_pending_purchases(user)
    fill = fill_purchase(
        paste,
        settings=EveBuybackSettings.load(),
        character=character,
        facility_key=facility_key,
        use_reprocessing_implants=use_reprocessing_implants,
    )
    _check_fill(fill)
    return fill


def create_purchase_order(
    *,
    user,
    paste: str,
    source: str,
    character: EveCharacter | None = None,
    facility_key: str | None = None,
    use_reprocessing_implants: bool = False,
) -> BuybackPurchaseOrder:
    """Place a pending purchase from the current fill, or raise."""
    with transaction.atomic():
        source = (
            (source or BuybackPurchaseOrder.Source.STOCKPILE).strip().lower()
        )
        if source not in (
            BuybackPurchaseOrder.Source.PLANNER,
            BuybackPurchaseOrder.Source.STOCKPILE,
        ):
            raise PurchaseOrderError("source must be planner or stockpile")

        _lock_hangar_sales()
        fill = price_purchase(
            user,
            paste,
            character=character,
            facility_key=facility_key,
            use_reprocessing_implants=use_reprocessing_implants,
        )

        character_id, character_name = _order_character(character, user)
        order = BuybackPurchaseOrder.objects.create(
            status=BuybackPurchaseOrder.Status.PENDING,
            source=source,
            created_by=user,
            character_id=character_id,
            character_name=character_name,
            paste=paste,
            contract_total=fill.contract_total,
            sell_price_basis=fill.sell_price_basis,
            sell_markup=fill.sell_markup,
        )
        type_ids = [pick.type_id for pick in fill.picks]
        types = {
            eve_type.id: eve_type
            for eve_type in EveType.objects.filter(id__in=type_ids)
        }
        missing = [type_id for type_id in type_ids if type_id not in types]
        if missing:
            raise PurchaseOrderError(
                "Could not resolve item types. Try again later."
            )
        BuybackPurchaseOrderLine.objects.bulk_create(
            [
                BuybackPurchaseOrderLine(
                    order=order,
                    eve_type=types[pick.type_id],
                    name=pick.name,
                    quantity=pick.quantity,
                    unit_price=pick.unit_price,
                    line_total=pick.line_total,
                    fill_source=pick.fill_source,
                )
                for pick in fill.picks
            ]
        )
    notify_buyback_purchase_created_task.delay(order.pk)
    return order


def contract_coverage_note(order: BuybackPurchaseOrder) -> str:
    """How synced contract lines compare with this order.

    Empty when every line is covered. A sentence when nothing has synced.
    Otherwise one line per type the contract is short.
    """
    entity_ids = _match_entity_ids(order)
    sold = (
        _sold_by_type_since(entity_ids, order.created_at) if entity_ids else {}
    )
    if not sold:
        return (
            "Contract items have not synced yet, so this sale "
            "was not checked against a contract."
        )
    allocated = _allocated_before_order(order)
    cover = _outbound_cover_for_order(order, allocated)
    gaps = []
    for line in order.lines.all():
        have = cover.get(line.eve_type_id, 0)
        need = int(line.quantity)
        if have < need:
            gaps.append(f"- {line.name}: contract has {have:,} of {need:,}")
    if not gaps:
        return ""
    return "Contract is missing items:\n" + "\n".join(gaps)


def complete_purchase_order(order: BuybackPurchaseOrder, user) -> None:
    with transaction.atomic():
        order = (
            BuybackPurchaseOrder.objects.select_for_update()
            .prefetch_related("lines")
            .get(pk=order.pk)
        )
        if order.status != BuybackPurchaseOrder.Status.PENDING:
            raise PurchaseOrderError("Only pending orders can be completed.")
        allocated = _allocated_before_order(order)
        cover = _outbound_cover_for_order(order, allocated)
        if not any(qty > 0 for qty in cover.values()):
            raise PurchaseOrderError(
                "No matching outbound contract has synced for this order yet."
            )
        if not _outbound_available_for_order(order, allocated):
            _apply_outbound_fill(order, cover)
        order.status = BuybackPurchaseOrder.Status.COMPLETED
        order.completed_at = timezone.now()
        order.completed_by = user
        _clear_stall(order)
        order.save(
            update_fields=[
                "status",
                "completed_at",
                "completed_by",
                "settlement_changed_at",
                "stalled_reminder_at",
                "updated_at",
            ]
        )
    # After commit so the worker loads COMPLETED, not still-pending.
    notify_buyback_purchase_status_changed_task.delay(order.pk)


def mark_contract_up(order: BuybackPurchaseOrder) -> None:
    """Buyback team has put the in-game contract up. Ping the buyer next."""
    with transaction.atomic():
        order = BuybackPurchaseOrder.objects.select_for_update().get(
            pk=order.pk
        )
        if order.status != BuybackPurchaseOrder.Status.PENDING:
            raise PurchaseOrderError("Only pending orders can be updated.")
        if (
            order.settlement_step
            != BuybackPurchaseOrder.SettlementStep.CONTRACT_UP
        ):
            raise PurchaseOrderError("The contract is already marked up.")
        order.settlement_step = (
            BuybackPurchaseOrder.SettlementStep.AWAITING_ACCEPT
        )
        _clear_stall(order)
        order.save(
            update_fields=[
                "settlement_step",
                "settlement_changed_at",
                "stalled_reminder_at",
                "updated_at",
            ]
        )
    notify_buyback_contract_up_task.delay(order.pk)


def accept_purchase_contract(order: BuybackPurchaseOrder, user) -> None:
    """Buyer accepted the contract. Close the sale and keep its lines."""
    with transaction.atomic():
        order = BuybackPurchaseOrder.objects.select_for_update().get(
            pk=order.pk
        )
        if order.status != BuybackPurchaseOrder.Status.PENDING:
            raise PurchaseOrderError("Only pending orders can be completed.")
        if (
            order.settlement_step
            != BuybackPurchaseOrder.SettlementStep.AWAITING_ACCEPT
        ):
            raise PurchaseOrderError(
                "Waiting for the buyback team to mark the contract up."
            )
        order.status = BuybackPurchaseOrder.Status.COMPLETED
        order.completed_at = timezone.now()
        order.completed_by = user
        _clear_stall(order)
        order.save(
            update_fields=[
                "status",
                "completed_at",
                "completed_by",
                "settlement_changed_at",
                "stalled_reminder_at",
                "updated_at",
            ]
        )
    notify_buyback_purchase_status_changed_task.delay(order.pk)


def close_open_sale(order: BuybackPurchaseOrder, user) -> None:
    """Buyback team closes a sale thread that predates Contract up."""
    with transaction.atomic():
        order = BuybackPurchaseOrder.objects.select_for_update().get(
            pk=order.pk
        )
        if order.status != BuybackPurchaseOrder.Status.PENDING:
            raise PurchaseOrderError("Only pending orders can be closed.")
        if (
            order.settlement_step
            != BuybackPurchaseOrder.SettlementStep.MANUAL_CLOSE
        ):
            raise PurchaseOrderError("This sale is not waiting to be closed.")
        order.status = BuybackPurchaseOrder.Status.COMPLETED
        order.completed_at = timezone.now()
        order.completed_by = user
        _clear_stall(order)
        order.save(
            update_fields=[
                "status",
                "completed_at",
                "completed_by",
                "settlement_changed_at",
                "stalled_reminder_at",
                "updated_at",
            ]
        )
    notify_buyback_purchase_status_changed_task.delay(order.pk)


def _cancel_locked(order: BuybackPurchaseOrder, *, reason: str) -> None:
    """Mark a locked pending order cancelled. Caller holds the row lock."""
    order.status = BuybackPurchaseOrder.Status.CANCELLED
    order.completed_at = timezone.now()
    order.cancel_reason = reason
    _clear_stall(order)
    order.save(
        update_fields=[
            "status",
            "completed_at",
            "cancel_reason",
            "settlement_changed_at",
            "stalled_reminder_at",
            "updated_at",
        ]
    )


def cancel_purchase_order(
    order: BuybackPurchaseOrder, *, reason: str = ""
) -> None:
    with transaction.atomic():
        order = BuybackPurchaseOrder.objects.select_for_update().get(
            pk=order.pk
        )
        if order.status != BuybackPurchaseOrder.Status.PENDING:
            raise PurchaseOrderError("Only pending orders can be cancelled.")
        _cancel_locked(order, reason=reason)
    notify_buyback_purchase_status_changed_task.delay(order.pk)


def cancel_stalled_contract_up(
    order_id: int, *, stalled_before, reason: str
) -> bool:
    """Cancel a sale still waiting on Contract up, unless it moved.

    Re-checks under the row lock so a coordinator pressing Contract up
    during the sweep is not cancelled.
    """
    with transaction.atomic():
        order = (
            BuybackPurchaseOrder.objects.select_for_update()
            .filter(
                pk=order_id,
                status=BuybackPurchaseOrder.Status.PENDING,
                settlement_step=(
                    BuybackPurchaseOrder.SettlementStep.CONTRACT_UP
                ),
                settlement_changed_at__lte=stalled_before,
            )
            .first()
        )
        if order is None:
            return False
        _cancel_locked(order, reason=reason)
    notify_buyback_purchase_status_changed_task.delay(order.pk)
    return True


def discord_ack_order(
    order: BuybackPurchaseOrder, *, action: str, actor
) -> BuybackPurchaseOrder:
    action = (action or "").strip().lower()
    if action == "complete":
        complete_purchase_order(order, actor)
    elif action == "contract_up":
        mark_contract_up(order)
    elif action == "contract_accepted":
        accept_purchase_contract(order, actor)
    elif action == "close":
        close_open_sale(order, actor)
    elif action == "cancel":
        cancel_purchase_order(order)
    else:
        raise PurchaseOrderError("Unknown Discord ack action.")
    order.refresh_from_db()
    return order


def try_complete_from_outbound_contracts() -> int:
    """Complete pending orders fully covered by synced outbound contracts.

    The hourly refresh does not call this. A sale closes when the buyer
    presses Contract accepted, including when the contract is short.
    """
    completed_ids: list[int] = []
    allocated: dict[tuple[int, int], int] = {}
    with transaction.atomic():
        pending = (
            BuybackPurchaseOrder.objects.filter(
                status=BuybackPurchaseOrder.Status.PENDING,
                character_id__isnull=False,
            )
            .prefetch_related("lines")
            .order_by("created_at", "pk")
        )
        for order in pending:
            if not _outbound_available_for_order(order, allocated):
                continue
            order.status = BuybackPurchaseOrder.Status.COMPLETED
            order.completed_at = timezone.now()
            _clear_stall(order)
            order.save(
                update_fields=[
                    "status",
                    "completed_at",
                    "settlement_changed_at",
                    "stalled_reminder_at",
                    "updated_at",
                ]
            )
            _allocate_order_lines(order, allocated)
            completed_ids.append(order.pk)
    for order_id in completed_ids:
        notify_buyback_purchase_status_changed_task.delay(order_id)
    return len(completed_ids)
