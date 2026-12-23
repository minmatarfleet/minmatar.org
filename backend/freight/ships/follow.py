"""Following hauls by the contracts the site already mirrors.

ESI has no contract event and no ship names in contracts, so a contract is
matched by who sent it, who it is for, when, its description and the hulls
in it. Reads the database only: the character sync fetches the contracts
(``Audiences.ship_haulers`` in ``eveonline/character_sync.py``).
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.models import EveCharacterContract
from freight.models import (
    FreightSettings,
    ShipBooking,
    ShipHaulWait,
    ShipRun,
)
from freight.ships import messages, rules
from market.helpers.pricing import get_prices_by_type_id

logger = logging.getLogger(__name__)

Booking = ShipBooking.Status
Problem = ShipBooking.Problem

ITEM_EXCHANGE = "item_exchange"
OUTSTANDING = "outstanding"
ACCEPTED = frozenset({"finished", "finished_issuer", "finished_contractor"})
SHIP_CATEGORY = 6
# What may travel inside a ship: modules, charges, drones, fighters and
# subsystems (the fit), and boosters.
CARGO_CATEGORIES = frozenset({7, 8, 18, 32, 87})
BOOSTER_GROUP = 303
# Capital pilots are asked about a route once a day at most.
ASK_AGAIN_AFTER = timedelta(days=1)


def follow_ships() -> int:
    """Every ten minutes: read what the contracts say, and tell pilots."""
    changed = follow_bookings()
    changed += drop_unsent()
    finish_runs()
    tell_when_room()
    ask_haulers()
    return changed


# Contracts


def _contracts(sender_ids, since) -> dict[tuple[int, int], list]:
    """(from, to) -> contracts, newest first."""
    out: dict[tuple[int, int], list] = defaultdict(list)
    for contract in (
        EveCharacterContract.objects.filter(
            type=ITEM_EXCHANGE,
            issuer_id__in=sender_ids,
            date_issued__gte=since,
        )
        .prefetch_related("items")
        .order_by("-date_issued", "-contract_id")
    ):
        out[(contract.issuer_id, contract.assignee_id)].append(contract)
    return out


def _alive(contract) -> bool:
    if contract.status in ACCEPTED:
        return True
    return contract.status == OUTSTANDING and (
        contract.date_expired is None or contract.date_expired > timezone.now()
    )


def _title_matches(contract, title: str) -> bool:
    return " ".join(contract.title.split()).lower() == title.lower()


def _hulls(contract, types) -> Counter:
    hulls: Counter = Counter()
    for item in contract.items.all():
        eve_type = types.get(item.type_id)
        if (
            item.is_included
            and eve_type
            and eve_type.eve_group.eve_category_id == SHIP_CATEGORY
        ):
            hulls[item.type_id] += item.quantity
    return hulls


def _pick(contracts, title, booked: Counter, types, taken: set):
    """The contract that is this booking's: the right description and
    ships first, then the right ships, then the newest."""
    free = [
        contract
        for contract in contracts
        if contract.contract_id not in taken and _alive(contract)
    ]
    if not free:
        return None
    free.sort(
        key=lambda contract: (
            contract.items_fetched_at is not None
            and _hulls(contract, types) == booked,
            _title_matches(contract, title),
            contract.date_issued,
        ),
        reverse=True,
    )
    return free[0]


def _names(counts: Counter, types) -> str:
    """ "a Huginn and 2 Bhaalgorns" without guessing plurals: "Huginn,
    2 x Bhaalgorn"."""
    return ", ".join(
        (f"{count} x " if count > 1 else "")
        + (types[type_id].name if type_id in types else "Unknown item")
        for type_id, count in counts.items()
    )


def _problem(contract, booking, types, prices, room) -> tuple[str, str, int]:
    """(problem, what is in it, value of the contents)."""
    included: Counter = Counter()
    for item in contract.items.all():
        if item.is_included:
            included[item.type_id] += item.quantity
    value = sum(
        prices.get(type_id, 0) * count for type_id, count in included.items()
    )
    hulls = _hulls(contract, types)
    booked = Counter(item.type_id for item in booking.items.all())
    if hulls != booked:
        return Problem.SHIPS, _names(hulls, types) or "no ships", value
    if (contract.price or 0) > 0:
        return Problem.PRICE, f"{int(contract.price):,}", value
    loose: Counter = Counter()
    for type_id, count in included.items():
        eve_type = types.get(type_id)
        if type_id in hulls or eve_type is None:
            continue
        group = eve_type.eve_group
        if (
            group.eve_category_id not in CARGO_CATEGORIES
            and group.id != BOOSTER_GROUP
        ):
            loose[type_id] += count
    if loose:
        return Problem.CARGO, _names(loose, types), value
    if value > room:
        return Problem.VALUE, "", value
    return Problem.NONE, "", value


def _bookings():
    return list(
        ShipBooking.objects.filter(status__in=ShipBooking.HOLDING)
        .select_related(
            "run__hauler__user",
            "run__character",
            "run__origin",
            "run__destination",
            "pilot",
            "character",
        )
        .prefetch_related("items")
        .order_by("created_at", "pk")
    )


def follow_bookings() -> int:
    bookings = _bookings()
    if not bookings:
        return 0
    since = min(booking.created_at for booking in bookings)
    contracts = _contracts(
        {b.character.character_id for b in bookings}
        | {b.run.character.character_id for b in bookings},
        since,
    )
    type_ids = {
        item.type_id
        for rows in contracts.values()
        for contract in rows
        for item in contract.items.all()
    }
    types = {
        eve_type.id: eve_type
        for eve_type in EveType.objects.filter(id__in=type_ids).select_related(
            "eve_group"
        )
    }
    prices = get_prices_by_type_id(list(type_ids)) if type_ids else {}
    names = rules.places()
    taken = {
        contract_id
        for booking in bookings
        for contract_id in (booking.contract_id, booking.return_contract_id)
        if contract_id
    }
    changed = 0
    for booking in bookings:
        try:
            with transaction.atomic():
                changed += _follow(
                    booking.pk, contracts, types, prices, names, taken
                )
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Could not follow ship booking %s", booking.pk)
    return changed


def _follow(pk, contracts, types, prices, names, taken) -> bool:
    # The same lock as booking and cancelling, so a pilot's cancel and this
    # never overwrite each other.
    settings = FreightSettings.objects.select_for_update().get(
        pk=FreightSettings.load().pk
    )
    booking = (
        ShipBooking.objects.select_related(
            "run__hauler__user",
            "run__character",
            "run__origin",
            "run__destination",
            "pilot",
            "character",
        )
        .prefetch_related("items")
        .get(pk=pk)
    )
    if booking.status not in ShipBooking.HOLDING:
        return False
    place = names.get(booking.run.destination_id)
    title = rules.contract_title(
        booking.character.character_name,
        place.name if place else booking.run.destination.solar_system_name,
    )
    if booking.status in ShipBooking.WITH_HAULER:
        return _follow_back(booking, contracts, title, types, taken)
    return _follow_out(
        booking, contracts, title, types, prices, taken, settings
    )


def _since(rows, moment):
    return [row for row in rows if moment is None or row.date_issued >= moment]


def _booked_hulls(booking) -> Counter:
    return Counter(item.type_id for item in booking.items.all())


def _follow_out(
    booking, contracts, title, types, prices, taken, settings
) -> bool:
    """Pilot to hauler."""
    pair = (
        booking.character.character_id,
        booking.run.character.character_id,
    )
    contract = _pick(
        _since(contracts.get(pair, []), booking.created_at),
        title,
        _booked_hulls(booking),
        types,
        taken - {booking.contract_id},
    )
    before = (
        booking.status,
        booking.contract_id,
        booking.problem,
        booking.contract_checked,
    )
    if contract is None:
        # Never sent, or taken back, refused or expired.
        booking.status = Booking.BOOKED
        booking.contract_id = None
        booking.problem = Problem.NONE
        booking.problem_detail = ""
        booking.contract_checked = False
    else:
        booking.contract_id = contract.contract_id
        taken.add(contract.contract_id)
        if contract.items_fetched_at is not None:
            others = rules.loads([booking.run_id])[booking.run_id].value
            room = (
                rules.hauler_limit(booking.run.hauler, settings)
                - others
                + booking.value
            )
            problem, detail, _ = _problem(
                contract, booking, types, prices, room
            )
            booking.problem = problem
            booking.problem_detail = detail[:255]
            booking.contract_checked = True
        else:
            booking.contract_checked = False
        if contract.status in ACCEPTED:
            booking.status = Booking.ON_BOARD
            booking.accepted_at = contract.date_completed or timezone.now()
        else:
            booking.status = Booking.SENT
    after = (
        booking.status,
        booking.contract_id,
        booking.problem,
        booking.contract_checked,
    )
    if after == before:
        return False
    booking.save(
        update_fields=[
            "status",
            "contract_id",
            "problem",
            "problem_detail",
            "contract_checked",
            "accepted_at",
        ]
    )
    return True


def _follow_back(booking, contracts, title, types, taken) -> bool:
    """Hauler to pilot."""
    pair = (
        booking.run.character.character_id,
        booking.character.character_id,
    )
    contract = _pick(
        _since(contracts.get(pair, []), booking.accepted_at),
        title,
        _booked_hulls(booking),
        types,
        taken - {booking.return_contract_id},
    )
    if contract is None:
        if booking.status == Booking.ON_BOARD:
            return False
        booking.status = Booking.ON_BOARD
        booking.return_contract_id = None
        booking.save(update_fields=["status", "return_contract_id"])
        return True
    taken.add(contract.contract_id)
    is_new = booking.return_contract_id != contract.contract_id
    booking.return_contract_id = contract.contract_id
    if contract.status in ACCEPTED:
        booking.status = Booking.DELIVERED
        booking.finished_at = contract.date_completed or timezone.now()
        booking.save(
            update_fields=["status", "return_contract_id", "finished_at"]
        )
        return True
    if not is_new:
        return False
    booking.status = Booking.RETURNED
    booking.save(update_fields=["status", "return_contract_id"])
    messages.tell_to_accept(booking)
    return True


# Time


def drop_unsent() -> int:
    """No contract by the end of the last day to send it: the room goes to
    someone else. A contract that is there keeps its place."""
    dropped = 0
    for pk in ShipBooking.objects.filter(
        status=Booking.BOOKED,
        run__status__in=ShipRun.LIVE,
        run__leaves_on__lte=rules.today(),
    ).values_list("pk", flat=True):
        with transaction.atomic():
            booking = (
                ShipBooking.objects.select_for_update()
                .select_related("run__character", "run__destination", "pilot")
                .get(pk=pk)
            )
            if booking.status != Booking.BOOKED:
                continue
            booking.status = Booking.CANCELLED
            booking.finished_at = timezone.now()
            booking.save(update_fields=["status", "finished_at"])
            messages.tell_not_sent(booking)
            dropped += 1
    return dropped


def finish_runs() -> None:
    """A run is over when nothing it carried is left to deliver, or when the
    day came and nobody's ships are on it."""
    over = ShipRun.objects.exclude(bookings__status__in=ShipBooking.HOLDING)
    now = timezone.now()
    over.filter(status=ShipRun.Status.ARRIVED).update(
        status=ShipRun.Status.DONE, finished_at=now
    )
    past = over.filter(
        status__in=(*ShipRun.LOADING, ShipRun.Status.CHECKING),
        leaves_on__lt=rules.today(),
    )
    past.filter(bookings__status=Booking.DELIVERED).update(
        status=ShipRun.Status.DONE, finished_at=now
    )
    past.update(status=ShipRun.Status.CANCELLED, finished_at=now)


# Pilots waiting


def tell_when_room() -> None:
    settings = FreightSettings.load()
    if not rules.program_room(settings):
        return
    waits = ShipHaulWait.objects.filter(origin__isnull=True)
    rows = list(waits.select_related("user"))
    if not rows:
        return
    with transaction.atomic():
        for wait in rows:
            if rules.can_see_ships(wait.user):
                messages.tell_room([wait.user], f"ship-room:{wait.pk}")
        waits.filter(pk__in=[wait.pk for wait in rows]).delete()


def ask_haulers() -> None:
    """Ask capital pilots to take a route pilots are waiting on, unless
    someone already does or they were asked within a day."""
    by_route: dict[tuple[int, int], list[ShipHaulWait]] = defaultdict(list)
    for wait in ShipHaulWait.objects.filter(
        origin__isnull=False
    ).select_related("user"):
        by_route[(wait.origin_id, wait.destination_id)].append(wait)
    if not by_route:
        return
    names = rules.places()
    offered = set(
        ShipRun.objects.filter(
            status__in=(ShipRun.Status.CHECKING, ShipRun.Status.OPEN),
            leaves_on__gt=rules.today(),
        ).values_list("origin_id", "destination_id")
    )
    now = timezone.now()
    for route, waits in by_route.items():
        if route in offered or not all(place in names for place in route):
            continue
        asked = [w.haulers_asked_at for w in waits if w.haulers_asked_at]
        if asked and max(asked) > now - ASK_AGAIN_AFTER:
            continue
        with transaction.atomic():
            ShipHaulWait.objects.filter(
                pk__in=[wait.pk for wait in waits]
            ).update(haulers_asked_at=now)
            messages.ask_for_hauler(
                names[route[0]],
                names[route[1]],
                [wait.user_id for wait in waits],
                f"ship-wanted:{route[0]}:{route[1]}:{now.date().isoformat()}",
            )
