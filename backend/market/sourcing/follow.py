"""Following claims by what the site already stores about the pilots.

Reads the database only: the character sync fetches a pilot's market orders
and purchases until their claim has started, and the contracts of whoever pays
(``Audiences.sourcing_*`` in ``eveonline/character_sync.py``).
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from eveonline.character_sync import (
    CONTRACT_ITEMS,
    CONTRACTS,
    ORDERS,
    WALLET,
)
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

logger = logging.getLogger(__name__)

Status = SourcingClaim.Status
Problem = SourcingClaim.Problem

ITEM_EXCHANGE = "item_exchange"
OUTSTANDING = "outstanding"
ACCEPTED = frozenset({"finished", "finished_issuer", "finished_contractor"})
# Ways a right contract ends that aren't the pilot's doing. "outstanding" here
# is one past its expiry.
LET_DOWN = frozenset({OUTSTANDING, "rejected", "expired"})
START_REMINDER = timedelta(days=1)
DUE_REMINDER = timedelta(days=2)
# How long past a date to wait for a fresh look at the pilot's orders, or at
# our contracts: what they did in time may not be stored yet.
WAIT_FOR_SYNC = timedelta(days=1)
# ESI hands out answers this old, so only a read this long after a date shows
# everything done by then.
ESI_CACHE = timedelta(hours=1)
# To send a contract again that we let expire or rejected.
SEND_AGAIN = timedelta(days=3)


class Contracts:
    """The stored contracts between pilots with claims and whoever pays."""

    def __init__(self, claim_ids):
        self.by_id: dict[int, EveCharacterContract] = {}
        self.by_pair = defaultdict(list)
        claims = list(
            SourcingClaim.objects.filter(
                pk__in=claim_ids,
                pilot__isnull=False,
                item__posting__character__isnull=False,
            ).values_list(
                "pilot_id",
                "item__posting__character__character_id",
                "claimed_at",
            )
        )
        owners = dict(
            EveCharacter.objects.filter(
                user_id__in={pilot for pilot, *_ in claims}
            ).values_list("character_id", "user_id")
        )
        wanted = Q(
            contract_id__in=list(
                SourcingDelivery.objects.filter(
                    claim__in=claim_ids, paid_at=None
                ).values_list("contract_id", flat=True)
            )
        )
        if claims:
            wanted |= Q(
                issuer_id__in=owners,
                assignee_id__in={payer for _, payer, _ in claims},
                date_issued__gte=min(since for *_, since in claims),
            )
        for contract in (
            EveCharacterContract.objects.filter(wanted, type=ITEM_EXCHANGE)
            .prefetch_related("items")
            .order_by("date_issued", "contract_id")
        ):
            self.by_id[contract.contract_id] = contract
        for contract in self.by_id.values():
            pilot = owners.get(contract.issuer_id)
            self.by_pair[(pilot, contract.assignee_id)].append(contract)

    def of(self, claim: SourcingClaim) -> list[EveCharacterContract]:
        """The pilot's contracts to the payer, sent while the claim stood."""
        payer = claim.item.posting.character.character_id
        return [
            contract
            for contract in self.by_pair.get((claim.pilot_id, payer), [])
            if claim.claimed_at <= contract.date_issued <= claim.due_at
        ]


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
    contracts = Contracts(ids)
    jita = baseline_location()
    changed = 0
    for pk in ids:
        try:
            changed += _follow(pk, contracts, jita)
        except Exception:  # pylint: disable=broad-exception-caught
            # The other pilots' claims don't wait for this one.
            logger.exception("Could not follow sourcing claim %s", pk)
    return changed


def _follow(pk: int, contracts: Contracts, jita) -> bool:
    with transaction.atomic():
        locked = SourcingClaim.objects.select_for_update().filter(pk=pk)
        row = locked.first()
        if row is None or row.status != Status.ACTIVE:
            return False
        claim = _load(pk)
        if claim.item.posting.character is None:
            # Nobody is left to accept a contract.
            close(claim, Status.STOPPED)
            messages.tell_ended(claim)
            return True
        changed = _settle(claim, contracts)
        pending = False
        if claim.pilot is not None:
            matched, pending = _match(claim, contracts, jita)
            changed = matched or changed
        claim = _load(pk)
        held = delivered(claim)
        if held >= claim.quantity and all(
            row.paid_at for row in claim.deliveries.all()
        ):
            close(claim, Status.DONE)
            return True
        if claim.pilot is None:
            if held < claim.quantity:
                return _end(claim, held, Status.STOPPED)
            return changed
        now = timezone.now()
        if claim.started_at is None and _started(claim, contracts):
            claim.started_at = now
            claim.save(update_fields=["started_at"])
            changed = True
        return _dates(claim, held, pending, now) or changed


def _load(pk: int) -> SourcingClaim:
    return (
        SourcingClaim.objects.select_related(
            "pilot", "item__eve_type", "item__posting__character"
        )
        .prefetch_related("deliveries")
        .get(pk=pk)
    )


def _end(claim: SourcingClaim, held: int, status: str) -> bool:
    if held:
        # What is on a contract is still bought.
        dropped = claim.quantity - held
        keep(claim, held)
        messages.tell_rest_ended(claim, dropped)
    else:
        close(claim, status)
        messages.tell_ended(claim)
    return True


def _dates(claim: SourcingClaim, held: int, pending: bool, now) -> bool:
    """``pending``: a contract of theirs whose items aren't read yet."""
    if held >= claim.quantity:
        return False
    if claim.due_at <= now:
        return _all_read(claim, claim.due_at, pending, now) and _end(
            claim, held, Status.LATE
        )
    if claim.started_at is None and claim.start_by <= now:
        return (
            _all_read(claim, claim.start_by, pending, now)
            and (
                claim.start_by + WAIT_FOR_SYNC <= now
                or _orders_read(claim, claim.start_by)
            )
            and _end(claim, held, Status.NOT_STARTED)
        )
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


def _all_read(claim: SourcingClaim, moment, pending: bool, now) -> bool:
    """The payer's contracts up to ``moment``, waiting a day at most."""
    if moment + WAIT_FOR_SYNC <= now:
        return True
    return not pending and _contracts_read(claim, moment)


def _contracts_read(claim: SourcingClaim, moment) -> bool:
    return (
        EveCharacterSyncState.objects.filter(
            character=claim.item.posting.character_id,
            section__in=(CONTRACTS, CONTRACT_ITEMS),
            synced_at__gte=moment + ESI_CACHE,
        ).count()
        == 2
    )


def _orders_read(claim: SourcingClaim, moment) -> bool:
    """The orders and purchases of every character of the pilot we read."""
    synced = EveCharacterSyncState.objects.filter(
        character__user=claim.pilot,
        section__in=(ORDERS, WALLET),
        synced_at__isnull=False,
    )
    return (
        synced.filter(section=ORDERS).exists()
        and synced.filter(section=WALLET).exists()
        and not synced.filter(synced_at__lt=moment + ESI_CACHE).exists()
    )


def _started(claim: SourcingClaim, contracts: Contracts) -> bool:
    """A buy order in the Forge, a purchase since the claim, or a contract
    with the item, even one that isn't right yet, from any of the pilot's
    characters."""
    type_id = claim.item.eve_type_id
    return (
        any(
            _items(contract, included=True)[type_id]
            for contract in contracts.of(claim)
            if _alive(contract)
        )
        or EveCharacterMarketOrder.objects.filter(
            Q(state=EveCharacterMarketOrder.STATE_OPEN)
            | Q(
                issued__gte=claim.claimed_at,
                volume_remain__lt=F("volume_total"),
            ),
            character__user=claim.pilot,
            type_id=type_id,
            is_buy_order=True,
            region_id=baseline_region_id(),
            # Not one left behind by a character we can't read any more.
            updated_at__gte=claim.claimed_at,
        ).exists()
        or EveCharacterWalletTransaction.objects.filter(
            character__user=claim.pilot,
            type_id=type_id,
            is_buy=True,
            date__gte=claim.claimed_at,
        ).exists()
    )


# Contracts


def _alive(contract: EveCharacterContract) -> bool:
    if contract.status in ACCEPTED:
        return True
    return contract.status == OUTSTANDING and (
        contract.date_expired is None or contract.date_expired > timezone.now()
    )


def _fell_through(
    claim: SourcingClaim, contract: EveCharacterContract | None
) -> bool:
    """Gone, and not perhaps accepted just before it expired."""
    if contract is None:
        return True
    if _alive(contract):
        return False
    return (
        contract.status != OUTSTANDING
        or contract.date_expired + WAIT_FOR_SYNC <= timezone.now()
        or _contracts_read(claim, contract.date_expired)
    )


def _settle(claim: SourcingClaim, contracts: Contracts) -> bool:
    """What became of the contracts that count toward the claim."""
    changed = False
    for row in claim.deliveries.all():
        if row.paid_at:
            continue
        contract = contracts.by_id.get(row.contract_id)
        if contract is not None and contract.status in ACCEPTED:
            row.paid_at = timezone.now()
            row.save(update_fields=["paid_at"])
            changed = True
        elif _fell_through(claim, contract):
            row.delete()
            changed = True
            if contract is not None and contract.status in LET_DOWN:
                _send_again(claim, contract)
    return changed


def _send_again(claim: SourcingClaim, contract: EveCharacterContract) -> None:
    """We rejected a right contract or let it expire. We promised to buy, so
    the pilot gets time to send another."""
    again_by = timezone.now() + SEND_AGAIN
    if claim.due_at < again_by:
        claim.due_at = again_by
        claim.save(update_fields=["due_at"])
    messages.tell_send_again(claim, contract.contract_id)


def _match(
    claim: SourcingClaim, contracts: Contracts, jita
) -> tuple[bool, bool]:
    """Count the pilot's new contracts toward the claim. Returns whether
    anything changed, and whether one still waits for its items."""
    type_id = claim.item.eve_type_id
    mine = [contract for contract in contracts.of(claim) if _alive(contract)]
    pending = any(contract.items_fetched_at is None for contract in mine)
    counted: Counter = Counter()
    for contract_id, quantity in SourcingDelivery.objects.filter(
        contract_id__in=[contract.contract_id for contract in mine],
        claim__item__eve_type_id=type_id,
    ).values_list("contract_id", "quantity"):
        counted[contract_id] += quantity
    already = set(claim.deliveries.values_list("contract_id", flat=True))
    room = claim.quantity - sum(
        claim.deliveries.values_list("quantity", flat=True)
    )
    changed = False
    problem, about = Problem.NONE, None
    for contract in mine:
        accepted = contract.status in ACCEPTED
        included = _items(contract, included=True)
        # What another claim of theirs hasn't taken already.
        quantity = included[type_id] - counted[contract.contract_id]
        if (
            room <= 0
            or quantity <= 0
            or contract.items_fetched_at is None
            or contract.contract_id in already
            or (counted[contract.contract_id] and not accepted)
        ):
            continue
        wrong = _problem(claim, contract, included, room, jita)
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
    return changed, pending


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
