"""Following ship orders by the contracts the site already stores.

Reads the database only: the character sync fetches the contracts of an
order's two characters (``Audiences.ship_orders`` in
``eveonline/character_sync.py``).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.character_sync import CONTRACTS
from eveonline.models import (
    EveCharacter,
    EveCharacterContract,
    EveCharacterSyncState,
)
from market.models import ShipOrder, ShipOrderSettings
from market.ship_orders import messages
from market.ship_orders.service import close, reopen

Status = ShipOrder.Status
Problem = ShipOrder.Problem

ITEM_EXCHANGE = "item_exchange"
OUTSTANDING = "outstanding"
ACCEPTED = frozenset({"finished", "finished_issuer", "finished_contractor"})
# An accepted contract with one of these was some other sale.
ELSEWHERE = frozenset({Problem.WANTS, Problem.PLACE})
SHIP_CATEGORY = 6
# A released order's contract can still be accepted: contracts stand for four
# weeks at most.
RELEASED_FOLLOWED_FOR = timedelta(days=28)
# How long past the deadline to wait for a fresh look at the buyer's contracts.
WAIT_FOR_SYNC = timedelta(days=1)


def follow_orders() -> int:
    """Every ten minutes: end what nobody took, and read the contracts."""
    changed = lapse_open() + _without_account()
    orders = _followed()
    found = _match(orders)
    for order in orders:
        changed += _follow(order, found.get(order.pk))
    return changed


def _rows():
    return ShipOrder.objects.select_related(
        "buyer",
        "character",
        "destination",
        "supplier",
        "supplier_character",
    ).prefetch_related("lines")


def lapse_open() -> int:
    waited = timezone.now() - timedelta(
        days=ShipOrderSettings.load().open_days
    )
    count = 0
    for pk in ShipOrder.objects.filter(
        status=Status.OPEN, opened_at__lt=waited
    ).values_list("pk", flat=True):
        with transaction.atomic():
            order = _rows().select_for_update(of=("self",)).get(pk=pk)
            if order.status != Status.OPEN or order.opened_at >= waited:
                continue
            close(order, Status.LAPSED)
            messages.tell_lapsed(order)
            count += 1
    return count


def _without_account() -> int:
    """Orders whose buyer or supplier deleted their account (or left Discord,
    which deletes it). One with a contract up runs its course."""
    count = 0
    for pk in ShipOrder.objects.filter(
        Q(buyer=None, status__in=(Status.OPEN, *ShipOrder.WORKING))
        | Q(supplier=None, status__in=ShipOrder.WORKING)
    ).values_list("pk", flat=True):
        with transaction.atomic():
            order = _rows().select_for_update(of=("self",)).get(pk=pk)
            if order.buyer is None and order.status in (
                Status.OPEN,
                *ShipOrder.WORKING,
            ):
                close(order, Status.CANCELLED)
                messages.tell_buyer_left(order)
            elif order.supplier is None and order.status in ShipOrder.WORKING:
                reopen(order)
            else:
                continue
            count += 1
    return count


def _followed() -> list[ShipOrder]:
    return list(
        _rows()
        .filter(
            Q(status__in=ShipOrder.WITH_SUPPLIER)
            | Q(
                status=Status.RELEASED,
                closed_at__gte=timezone.now() - RELEASED_FOLLOWED_FOR,
            )
        )
        .order_by("pk")
    )


# Contracts


def _alive(contract) -> bool:
    if contract.status in ACCEPTED:
        return True
    return contract.status == OUTSTANDING and (
        contract.date_expired is None or contract.date_expired > timezone.now()
    )


def _included(contract) -> Counter:
    out: Counter = Counter()
    for item in contract.items.all():
        if item.is_included:
            out[item.type_id] += item.quantity
    return out


def _ordered_hulls(order: ShipOrder) -> Counter:
    hulls: Counter = Counter()
    for line in order.lines.all():
        hulls[line.ship_id] += line.quantity
    return hulls


def _ship_types(contracts) -> set[int]:
    return set(
        EveType.objects.filter(
            id__in={
                item.type_id
                for contract in contracts
                for item in contract.items.all()
            },
            eve_group__eve_category_id=SHIP_CATEGORY,
        ).values_list("id", flat=True)
    )


def _another_sale(contract, order: ShipOrder) -> bool:
    """The same ships sold between the two pilots, but not for this order."""
    return (
        contract.status in ACCEPTED
        and _problem(contract, order)[0] in ELSEWHERE
    )


def _distance(contract, order: ShipOrder) -> tuple:
    """How far a contract with the right ships is from the order."""
    return (
        _problem(contract, order)[0] != Problem.NONE,
        _short(contract, order).total(),
        abs(order.price - int(contract.price or 0)),
        contract.status not in ACCEPTED,
        -contract.contract_id,
    )


def _match(orders) -> dict[int, tuple[object, bool]]:
    """Order -> (its contract, whether it holds the ships ordered).

    The contract an order is waiting on stays its own. Otherwise every order
    and contract with the same ships are compared, and the closest pairs are
    taken first, so two orders between the same pilots don't swap contracts.
    One contract never serves two orders.
    """
    if not orders:
        return {}
    characters = dict(
        EveCharacter.objects.filter(
            user_id__in={order.supplier_id for order in orders}
        ).values_list("character_id", "user_id")
    )
    by_pair = defaultdict(list)
    contracts = list(
        EveCharacterContract.objects.filter(
            Q(contract_id__in=[row.contract_id for row in orders])
            | Q(
                issuer_id__in=characters,
                assignee_id__in={row.character.character_id for row in orders},
                date_issued__gte=min(row.taken_at for row in orders),
            ),
            type=ITEM_EXCHANGE,
        )
        .prefetch_related("items")
        .order_by("-date_issued", "-contract_id")
    )
    for contract in contracts:
        if contract.issuer_id in characters:
            pair = (characters[contract.issuer_id], contract.assignee_id)
            by_pair[pair].append(contract)
    ship_types = _ship_types(contracts)

    def hulls(contract) -> Counter:
        return Counter(
            {
                type_id: count
                for type_id, count in _included(contract).items()
                if type_id in ship_types
            }
        )

    taken = set(
        ShipOrder.objects.filter(
            contract_id__in=[row.contract_id for row in contracts]
        ).values_list("contract_id", flat=True)
    )
    found: dict[int, tuple[object, bool]] = {}
    by_id = {row.contract_id: row for row in contracts}
    for order in orders:
        if order.contract_id in by_id:
            found[order.pk] = (by_id[order.contract_id], True)

    def free(order) -> list:
        pair = (order.supplier_id, order.character.character_id)
        return [
            contract
            for contract in by_pair.get(pair, [])
            if contract.contract_id not in taken
            and contract.date_issued >= order.taken_at
            and contract.items_fetched_at is not None
            and _alive(contract)
        ]

    looking = [
        order
        for order in orders
        if order.contract_id is None and order.status in ShipOrder.WORKING
    ]
    pairs = [
        (*_distance(contract, order), order.pk, contract)
        for order in looking
        for contract in free(order)
        if hulls(contract) == _ordered_hulls(order)
        and not _another_sale(contract, order)
    ]
    for *_, order_id, contract in sorted(pairs, key=lambda row: row[:-1]):
        if order_id not in found and contract.contract_id not in taken:
            found[order_id] = (contract, True)
            taken.add(contract.contract_id)
    for order in looking:
        if order.pk in found:
            continue
        other = next(
            (
                row
                for row in free(order)
                if row.status == OUTSTANDING and hulls(row)
            ),
            None,
        )
        if other is not None:
            found[order.pk] = (other, False)
            taken.add(other.contract_id)
    return found


def _names(counts: Counter) -> str:
    names = dict(
        EveType.objects.filter(id__in=counts).values_list("id", "name")
    )
    text = ", ".join(
        f"{count} × {names.get(type_id, 'unknown item')}"
        for type_id, count in counts.most_common()
    )
    return text if len(text) <= 300 else f"{text[:297]}..."


def _problem(contract, order: ShipOrder) -> tuple[str, str]:
    """What keeps a contract with the right ships from the buyer."""
    wants = Counter()
    for item in contract.items.all():
        if not item.is_included:
            wants[item.type_id] += item.quantity
    if wants:
        return Problem.WANTS, _names(wants)
    if contract.start_location_id not in (None, order.destination_id):
        return Problem.PLACE, ""
    if (contract.price or 0) > order.price:
        return Problem.PRICE, f"{int(contract.price):,}"
    return Problem.NONE, ""


def _short(contract, order: ShipOrder) -> Counter:
    """What the contract holds too little of."""
    wanted: Counter = Counter()
    for line in order.lines.all():
        for type_id, count in line.parts.items():
            wanted[int(type_id)] += count * line.quantity
    # Counter subtraction keeps only what falls short.
    return wanted - _included(contract)


def _missing(contract, order: ShipOrder) -> str:
    short = _short(contract, order)
    return _names(short) if short else ""


# Orders


@transaction.atomic
def _follow(seen: ShipOrder, found) -> bool:
    order = _rows().select_for_update(of=("self",)).get(pk=seen.pk)
    if (order.status, order.contract_id, order.supplier_id) != (
        seen.status,
        seen.contract_id,
        seen.supplier_id,
    ):
        # Changed since the contracts were matched: the next run has it.
        return False
    contract, exact = found or (None, False)
    if order.contract_id is not None:
        return _follow_contract(order, contract)
    if contract is None:
        return _set_problem(order, Problem.NONE, "")
    if contract.status in ACCEPTED:
        order.contract_id = contract.contract_id
        order.ready_at = order.ready_at or contract.date_issued
        return _done(order)
    if not exact:
        return _set_problem(order, Problem.SHIPS, "", contract)
    problem, detail = _problem(contract, order)
    if problem:
        return _set_problem(order, problem, detail, contract)
    return _ready(order, contract)


def _set_problem(order, problem, detail, contract=None) -> bool:
    if (order.problem, order.problem_detail) == (problem, detail):
        return False
    order.problem = problem
    order.problem_detail = detail
    order.save(update_fields=["problem", "problem_detail"])
    if problem:
        messages.tell_problem(order, contract.contract_id)
    return True


def _ready(order: ShipOrder, contract) -> bool:
    accept_by = contract.date_issued + timedelta(
        days=ShipOrderSettings.load().accept_days
    )
    if contract.date_expired is not None:
        accept_by = min(accept_by, contract.date_expired)
    order.status = Status.READY
    order.contract_id = contract.contract_id
    order.ready_at = timezone.now()
    order.accept_by = accept_by
    order.problem = order.problem_detail = ""
    order.missing = _missing(contract, order)
    order.save()
    messages.tell_ready(order)
    return True


def _done(order: ShipOrder) -> bool:
    close(order, Status.DONE)
    messages.tell_accepted(order)
    return True


def _read_since(order: ShipOrder) -> bool:
    """Whether the contracts were read after the deadline: until then the
    buyer may have accepted without the site knowing."""
    return (
        order.accept_by + WAIT_FOR_SYNC <= timezone.now()
        or EveCharacterSyncState.objects.filter(
            character__in=(order.character_id, order.supplier_character_id),
            section=CONTRACTS,
            synced_at__gte=order.accept_by,
        ).exists()
    )


def _follow_contract(order: ShipOrder, contract) -> bool:
    if contract is not None and contract.status in ACCEPTED:
        return _done(order)
    if order.status == Status.RELEASED:
        return False
    if (contract is not None and contract.status == "rejected") or (
        order.accept_by <= timezone.now() and _read_since(order)
    ):
        close(order, Status.RELEASED)
        messages.tell_released(order)
        return True
    if contract is not None and not _alive(contract):
        # The supplier took it back: they can send another.
        order.status = Status.SENT
        order.sent_at = order.sent_at or timezone.now()
        order.contract_id = None
        order.ready_at = order.accept_by = None
        order.missing = ""
        order.save()
        return True
    return False
