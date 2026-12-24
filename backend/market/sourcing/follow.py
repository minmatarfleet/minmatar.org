"""Following claims by what the site already stores about the pilots.

Reads the database only: the character sync fetches a pilot's market orders
and purchases until their claim has started, and the contracts of whoever pays
(``Audiences.sourcing_*`` in ``eveonline/character_sync.py``).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from eveonline.character_sync import CONTRACT_ITEMS, ORDERS
from eveonline.models import (
    EveCharacter,
    EveCharacterContract,
    EveCharacterMarketOrder,
    EveCharacterSyncState,
    EveCharacterWalletTransaction,
)
from market.helpers.pricing import baseline_location, baseline_region_id
from market.models import SourcingClaim, SourcingDelivery
from market.sourcing import messages
from market.sourcing.service import close, delivered, keep

Status = SourcingClaim.Status
Problem = SourcingClaim.Problem

ITEM_EXCHANGE = "item_exchange"
OUTSTANDING = "outstanding"
ACCEPTED = frozenset({"finished", "finished_issuer", "finished_contractor"})
START_REMINDER = timedelta(days=1)
DUE_REMINDER = timedelta(days=2)
# How long past a date to wait for a fresh look at the pilot's orders, or at
# our contracts: what they did in time may not be stored yet.
WAIT_FOR_SYNC = timedelta(days=1)


def follow_claims() -> int:
    """Every ten minutes: read the contracts and the buy orders, end claims
    nobody acted on, and remind pilots. Returns how many claims changed."""
    ids = list(
        SourcingClaim.objects.filter(status=Status.ACTIVE)
        .order_by("claimed_at", "pk")
        .values_list("pk", flat=True)
    )
    if not ids:
        return 0
    contracts = _contracts(ids)
    jita = baseline_location()
    return sum(_follow(pk, contracts, jita) for pk in ids)


def _follow(pk: int, contracts, jita) -> bool:
    with transaction.atomic():
        claim = _reload(SourcingClaim.objects.select_for_update().get(pk=pk))
        if claim.status != Status.ACTIVE:
            return False
        if claim.pilot is None or claim.item.posting.character_id is None:
            return _end(claim, Status.STOPPED)
        changed = _match(claim, contracts, jita)
        if changed:
            claim = _reload(claim)
        held = delivered(claim)
        if held >= claim.quantity and all(
            row.paid_at for row in claim.deliveries.all()
        ):
            close(claim, Status.DONE)
            return True
        now = timezone.now()
        if claim.started_at is None and (held or _started(claim)):
            claim.started_at = now
            claim.save(update_fields=["started_at"])
            changed = True
        return _dates(claim, held, now) or changed


def _reload(claim: SourcingClaim) -> SourcingClaim:
    return (
        SourcingClaim.objects.select_related(
            "pilot", "item__eve_type", "item__posting__character"
        )
        .prefetch_related("deliveries")
        .get(pk=claim.pk)
    )


def _end(claim: SourcingClaim, status: str) -> bool:
    if delivered(claim):
        # What is on a contract is still bought.
        keep(claim, delivered(claim))
        return True
    close(claim, status)
    messages.tell_ended(claim)
    return True


def _dates(claim: SourcingClaim, held: int, now) -> bool:
    if held >= claim.quantity:
        return False
    if claim.due_at <= now:
        return _contracts_read(claim, now) and _end(claim, Status.LATE)
    if claim.started_at is None and claim.start_by <= now:
        return _orders_read(claim, now) and _end(claim, Status.NOT_STARTED)
    if (
        claim.started_at is None
        and claim.start_reminded_at is None
        and claim.start_by - START_REMINDER <= now
    ):
        claim.start_reminded_at = now
        claim.save(update_fields=["start_reminded_at"])
        messages.remind_start(claim)
    elif claim.due_reminded_at is None and claim.due_at - DUE_REMINDER <= now:
        claim.due_reminded_at = now
        claim.save(update_fields=["due_reminded_at"])
        messages.remind_due(claim, claim.quantity - held)
    return False


# Whether what the pilot did in time has been read


def _orders_read(claim: SourcingClaim, now) -> bool:
    if claim.start_by + WAIT_FOR_SYNC <= now:
        return True
    synced = EveCharacterSyncState.objects.filter(
        character__user=claim.pilot, section=ORDERS, synced_at__isnull=False
    )
    return (
        synced.exists()
        and not synced.filter(synced_at__lt=claim.start_by).exists()
    )


def _contracts_read(claim: SourcingClaim, now) -> bool:
    return (
        claim.due_at + WAIT_FOR_SYNC <= now
        or EveCharacterSyncState.objects.filter(
            character=claim.item.posting.character_id,
            section=CONTRACT_ITEMS,
            synced_at__gte=claim.due_at,
        ).exists()
    )


def _started(claim: SourcingClaim) -> bool:
    """A buy order in the Forge, or a purchase since the claim, on any of the
    pilot's characters."""
    type_id = claim.item.eve_type_id
    return (
        EveCharacterMarketOrder.objects.filter(
            Q(state=EveCharacterMarketOrder.STATE_OPEN)
            | Q(
                issued__gte=claim.claimed_at,
                volume_remain__lt=F("volume_total"),
            ),
            character__user=claim.pilot,
            type_id=type_id,
            is_buy_order=True,
            region_id=baseline_region_id(),
        ).exists()
        or EveCharacterWalletTransaction.objects.filter(
            character__user=claim.pilot,
            type_id=type_id,
            is_buy=True,
            date__gte=claim.claimed_at,
        ).exists()
    )


# Contracts


def _contracts(claim_ids) -> dict[tuple[int, int], list]:
    """{(pilot, paying character): contracts}, oldest first."""
    claims = list(
        SourcingClaim.objects.filter(
            pk__in=claim_ids,
            pilot__isnull=False,
            item__posting__character__isnull=False,
        ).values_list(
            "pilot_id", "item__posting__character__character_id", "claimed_at"
        )
    )
    if not claims:
        return {}
    owners = dict(
        EveCharacter.objects.filter(
            user_id__in={pilot for pilot, *_ in claims}
        ).values_list("character_id", "user_id")
    )
    rows = (
        EveCharacterContract.objects.filter(
            type=ITEM_EXCHANGE,
            issuer_id__in=owners,
            assignee_id__in={payer for _, payer, _ in claims},
            date_issued__gte=min(since for *_, since in claims),
        )
        .prefetch_related("items")
        .order_by("date_issued", "contract_id")
    )
    out = defaultdict(list)
    for contract in rows:
        out[(owners[contract.issuer_id], contract.assignee_id)].append(
            contract
        )
    return out


def _alive(contract) -> bool:
    if contract.status in ACCEPTED:
        return True
    return contract.status == OUTSTANDING and (
        contract.date_expired is None or contract.date_expired > timezone.now()
    )


def _match(claim: SourcingClaim, contracts, jita) -> bool:
    """Count the pilot's contracts toward the claim, and drop the ones that
    fell through."""
    payer = claim.item.posting.character.character_id
    mine = {
        contract.contract_id: contract
        for contract in contracts.get((claim.pilot_id, payer), [])
    }
    changed = False
    for row in claim.deliveries.all():
        contract = mine.get(row.contract_id)
        if contract is None or row.paid_at:
            continue
        if contract.status in ACCEPTED:
            row.paid_at = timezone.now()
            row.save(update_fields=["paid_at"])
            changed = True
        elif not _alive(contract):
            row.delete()
            changed = True

    room = claim.quantity - sum(
        claim.deliveries.values_list("quantity", flat=True)
    )
    known = set(
        SourcingDelivery.objects.filter(contract_id__in=mine).values_list(
            "contract_id", flat=True
        )
    )
    problem, about = Problem.NONE, None
    for contract in mine.values():
        if (
            room <= 0
            or contract.contract_id in known
            or not claim.claimed_at <= contract.date_issued <= claim.due_at
            or contract.items_fetched_at is None
            or not _alive(contract)
        ):
            continue
        included = _items(contract, included=True)
        quantity = included.get(claim.item.eve_type_id, 0)
        if not quantity:
            continue
        wrong = _problem(claim, contract, included, room, jita)
        accepted = contract.status in ACCEPTED
        if wrong == Problem.WANTS and accepted:
            # A swap between the two, not this sale.
            continue
        if wrong and not accepted:
            # An accepted one was good enough for whoever pays.
            problem, about = problem or wrong, about or contract.contract_id
            continue
        quantity = min(quantity, room)
        SourcingDelivery.objects.create(
            claim=claim,
            contract_id=contract.contract_id,
            quantity=quantity,
            price=int(contract.price or 0),
            paid_at=timezone.now() if accepted else None,
        )
        room -= quantity
        changed = True
    if problem != claim.problem:
        claim.problem = problem
        claim.save(update_fields=["problem"])
        if problem:
            messages.tell_problem(claim, about)
        changed = True
    return changed


def _items(contract, included: bool) -> Counter:
    out: Counter = Counter()
    for item in contract.items.all():
        if item.is_included == included:
            out[item.type_id] += item.quantity
    return out


def _problem(claim, contract, included: Counter, room: int, jita) -> str:
    quantity = included[claim.item.eve_type_id]
    if _items(contract, included=False):
        return Problem.WANTS
    if len(included) > 1:
        return Problem.MIXED
    if jita is not None and contract.start_location_id not in (
        None,
        jita.location_id,
    ):
        return Problem.PLACE
    if quantity > room:
        return Problem.AMOUNT
    if (contract.price or 0) > quantity * claim.unit_price:
        return Problem.PRICE
    return Problem.NONE
