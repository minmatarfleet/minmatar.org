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

from eveonline.models import EveCharacter, EveCharacterContract
from market.models import ShipOrder, ShipOrderSettings
from market.ship_orders import messages
from market.ship_orders.service import close

Status = ShipOrder.Status
Problem = ShipOrder.Problem

ITEM_EXCHANGE = "item_exchange"
OUTSTANDING = "outstanding"
ACCEPTED = frozenset({"finished", "finished_issuer", "finished_contractor"})
SHIP_CATEGORY = 6
# A released order's contract can still be accepted: contracts stand for two
# weeks at most.
RELEASED_FOLLOWED_FOR = timedelta(days=14)


def follow_orders() -> int:
    """Every ten minutes: end what nobody took, and read the contracts."""
    changed = lapse_open()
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
        .exclude(supplier=None)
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


def _match(orders) -> dict[int, tuple[object, bool]]:
    """Order -> (its contract, whether it holds the ships ordered).

    The contract an order is waiting on stays its own. Otherwise exact ships
    are matched for every order before anything looser, so two orders between
    the same pilots can't swap contracts, and one never serves two.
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
            type=ITEM_EXCHANGE,
            issuer_id__in=characters,
            assignee_id__in={order.character.character_id for order in orders},
            date_issued__gte=min(order.taken_at for order in orders),
        )
        .prefetch_related("items")
        .order_by("-date_issued", "-contract_id")
    )
    for contract in contracts:
        pair = (characters[contract.issuer_id], contract.assignee_id)
        by_pair[pair].append(contract)
    ship_types = set(
        EveType.objects.filter(
            id__in={
                item.type_id
                for contract in contracts
                for item in contract.items.all()
            },
            eve_group__eve_category_id=SHIP_CATEGORY,
        ).values_list("id", flat=True)
    )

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
    for order in looking:
        wanted = _ordered_hulls(order)
        exact = [row for row in free(order) if hulls(row) == wanted]
        # An accepted one first, then one the buyer can accept as it is.
        best = max(
            exact,
            key=lambda row, o=order: (
                row.status in ACCEPTED,
                _problem(row, o)[0] == Problem.NONE,
                row.date_issued,
            ),
            default=None,
        )
        if best is not None:
            found[order.pk] = (best, True)
            taken.add(best.contract_id)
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
    if (contract.price or 0) > order.price:
        return Problem.PRICE, f"{int(contract.price):,}"
    wants = Counter()
    for item in contract.items.all():
        if not item.is_included:
            wants[item.type_id] += item.quantity
    if wants:
        return Problem.WANTS, _names(wants)
    if contract.start_location_id not in (None, order.destination_id):
        return Problem.PLACE, ""
    return Problem.NONE, ""


def _missing(contract, order: ShipOrder) -> str:
    wanted: Counter = Counter()
    for line in order.lines.all():
        for type_id, count in line.parts.items():
            wanted[int(type_id)] += count * line.quantity
    # Counter subtraction keeps only what falls short.
    short = wanted - _included(contract)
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


def _follow_contract(order: ShipOrder, contract) -> bool:
    if contract is not None and contract.status in ACCEPTED:
        return _done(order)
    if order.status == Status.RELEASED:
        return False
    if order.accept_by <= timezone.now() or (
        contract is not None and contract.status == "rejected"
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
