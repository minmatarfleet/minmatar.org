"""Following hauls by the contracts the site already mirrors.

ESI has no contract event and no ship names in contracts, so a contract is
matched by who sent it, who it is for, when, its description and the hulls
in it. Reads the database only: the character sync fetches the contracts
(``Audiences.ship_haulers`` in ``eveonline/character_sync.py``).
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import UTC, datetime, time, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from eveuniverse.models import EveType

from app.cache import cache_add
from eveonline.character_sync import CONTRACTS
from eveonline.models import EveCharacterContract, EveCharacterSyncState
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
# A wait nobody answered ends by itself.
WAIT_FOR = timedelta(days=14)
# Longer than the three days a contract stands.
ENDED_FOLLOWED_FOR = timedelta(days=4)
ESI_CONTRACT_CACHE = timedelta(minutes=5)
STOP_WAITING_AFTER = timedelta(hours=6)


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


def _exact(contract, booked: Counter, types) -> bool:
    return (
        contract.items_fetched_at is not None
        and _hulls(contract, types) == booked
    )


def _could_be(contract, title: str, types) -> bool:
    """Not the booked ships, but meant for this haul: worth showing what is
    wrong with it. One that was accepted moved ships only when it both
    carries the haul's name and holds some."""
    titled = _title_matches(contract, title)
    if contract.items_fetched_at is None:
        return titled
    holds_ships = bool(_hulls(contract, types))
    if contract.status in ACCEPTED:
        return titled and holds_ships
    return titled or holds_ships


def _best(contracts, title: str):
    return max(
        contracts,
        key=lambda contract: (
            contract.status in ACCEPTED,
            _title_matches(contract, title),
            contract.date_issued,
        ),
        default=None,
    )


def _match(bookings, contracts, types, names) -> dict[int, object]:
    """Booking -> its contract. Exact ships are matched for every booking
    before anything looser, so two bookings between the same characters
    can't swap contracts, and one contract never serves two of them."""
    back = {b.pk for b in bookings if b.status in ShipBooking.WITH_HAULER}
    ids = {
        contract.contract_id
        for rows in contracts.values()
        for contract in rows
    }
    taken = set()
    for pk, out_id, back_id in ShipBooking.objects.filter(
        Q(contract_id__in=ids) | Q(return_contract_id__in=ids)
    ).values_list("pk", "contract_id", "return_contract_id"):
        # A booking may keep or change the contract it is waiting on.
        waiting = pk in {b.pk for b in bookings}
        if not waiting or pk in back:
            taken.add(out_id)
        if not waiting or pk not in back:
            taken.add(back_id)
    found: dict[int, object] = {}

    def assign(booking, fits) -> None:
        free = [
            contract
            for contract in _candidates(booking, contracts, pk_back=back)
            if contract.contract_id not in taken
            and _alive(contract)
            and fits(contract)
        ]
        best = _best(free, _title(booking, names))
        if best is not None:
            found[booking.pk] = best
            taken.add(best.contract_id)

    live = [b for b in bookings if b.status in ShipBooking.HOLDING]
    ended = [b for b in bookings if b.status not in ShipBooking.HOLDING]
    for booking in live:
        booked = _booked_hulls(booking)
        assign(booking, lambda c, h=booked: _exact(c, h, types))
    for booking in ended:
        booked = _booked_hulls(booking)
        assign(
            booking,
            lambda c, h=booked: c.status in ACCEPTED and _exact(c, h, types),
        )
    for booking in live:
        if booking.pk not in found:
            title = _title(booking, names)
            assign(booking, lambda c, t=title: _could_be(c, t, types))
    return found


def _candidates(booking, contracts, pk_back: set[int]) -> list:
    pilot = booking.character.character_id
    hauler = booking.run.character.character_id
    if booking.pk in pk_back:
        return _since(contracts.get((hauler, pilot), []), booking.accepted_at)
    return _since(contracts.get((pilot, hauler), []), booking.created_at)


def _title(booking, names) -> str:
    place = names.get(booking.run.destination_id)
    return rules.contract_title(
        booking.character.character_name,
        place.name if place else booking.run.destination.solar_system_name,
    )


def _names(counts: Counter, types) -> str:
    """ "a Huginn and 2 Bhaalgorns" without guessing plurals: "Huginn,
    2 x Bhaalgorn"."""
    return ", ".join(
        (f"{count} x " if count > 1 else "")
        + (types[type_id].name if type_id in types else "Unknown item")
        for type_id, count in counts.items()
    )


def _counts(contract, included: bool) -> Counter:
    out: Counter = Counter()
    for item in contract.items.all():
        if item.is_included == included:
            out[item.type_id] += item.quantity
    return out


def _known(contract, types) -> bool:
    """A type the site has never heard of could be anything: not checked."""
    return all(item.type_id in types for item in contract.items.all())


def _value(contract, prices) -> int:
    return sum(
        prices.get(type_id, 0) * count
        for type_id, count in _counts(contract, True).items()
    )


def _problem(contract, booking, types, value, room, names) -> tuple[str, str]:
    """(problem, what is in it)."""
    included = _counts(contract, True)
    hulls = _hulls(contract, types)
    if hulls != _booked_hulls(booking):
        return Problem.SHIPS, _names(hulls, types) or "no ships"
    if (contract.price or 0) > 0:
        return Problem.PRICE, f"{int(contract.price):,}"
    wanted = _counts(contract, False)
    if wanted:
        return Problem.WANTS, _names(wanted, types)
    origin_id = booking.run.origin_id
    if contract.start_location_id not in (None, origin_id):
        place = names.get(origin_id)
        return (
            Problem.PLACE,
            place.name if place else booking.run.origin.solar_system_name,
        )
    loose: Counter = Counter()
    for type_id, count in included.items():
        group = types[type_id].eve_group
        if (
            type_id not in hulls
            and group.eve_category_id not in CARGO_CATEGORIES
            and group.id != BOOSTER_GROUP
        ):
            loose[type_id] += count
    if loose:
        return Problem.CARGO, _names(loose, types)
    if value > room:
        return Problem.VALUE, ""
    return Problem.NONE, ""


def _rows():
    return ShipBooking.objects.select_related(
        "run__hauler__user",
        "run__character",
        "run__origin",
        "run__destination",
        "pilot",
        "character",
    ).prefetch_related("items")


def _bookings() -> list[ShipBooking]:
    """Every live booking, and those ended lately without going on board:
    the site hears of an accepted contract up to half an hour late, and the
    hauler may have had the ships already."""
    return list(
        _rows()
        .filter(
            Q(status__in=ShipBooking.HOLDING)
            | Q(
                status=Booking.CANCELLED,
                accepted_at__isnull=True,
                finished_at__gte=timezone.now() - ENDED_FOLLOWED_FOR,
            )
        )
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
    found = _match(bookings, contracts, types, names)
    changed = 0
    for booking in bookings:
        contract = found.get(booking.pk)
        if contract is None and booking.status not in ShipBooking.HOLDING:
            continue
        try:
            with transaction.atomic():
                changed += _follow(booking, contract, types, prices, names)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Could not follow ship booking %s", booking.pk)
    return changed


def _follow(seen, contract, types, prices, names) -> bool:
    # The same lock as booking and cancelling, so a pilot's cancel and this
    # never overwrite each other.
    settings = rules.locked_settings()
    booking = _rows().get(pk=seen.pk)
    if booking.status != seen.status:
        # Changed since the contracts were matched: the next run has it.
        return False
    if booking.status in ShipBooking.WITH_HAULER:
        return _follow_back(booking, contract, types)
    if booking.status == Booking.CANCELLED:
        _bring_back(booking)
    return _follow_out(booking, contract, types, prices, names, settings)


def _bring_back(booking) -> None:
    """The hauler had the ships before the booking ended."""
    booking.finished_at = None
    run = booking.run
    if (
        run.status in ShipRun.LIVE
        or ShipRun.objects.filter(
            hauler=run.hauler, status__in=ShipRun.LIVE
        ).exists()
    ):
        return
    run.status = ShipRun.Status.CLOSED
    run.finished_at = None
    run.save(update_fields=["status", "finished_at"])


def _since(rows, moment):
    return [row for row in rows if moment is None or row.date_issued >= moment]


def _booked_hulls(booking) -> Counter:
    return Counter(item.type_id for item in booking.items.all())


def _follow_out(booking, contract, types, prices, names, settings) -> bool:
    """Pilot to hauler."""
    fields = (
        "status",
        "contract_id",
        "problem",
        "problem_detail",
        "contract_checked",
        "contents_value",
        "accepted_at",
        "finished_at",
    )
    before = [getattr(booking, field) for field in fields[:-2]]
    was_sent = booking.status == Booking.SENT
    if contract is None:
        # Never sent, or taken back, refused or expired.
        booking.status = Booking.BOOKED
        booking.contract_id = None
        _unread(booking)
    else:
        booking.contract_id = contract.contract_id
        _read(booking, contract, types, prices, names, settings)
        if contract.status in ACCEPTED and contract.items_fetched_at:
            booking.status = Booking.ON_BOARD
            booking.accepted_at = contract.date_completed or timezone.now()
        else:
            booking.status = Booking.SENT
    if [getattr(booking, field) for field in fields[:-2]] == before:
        return False
    booking.save(update_fields=fields)
    if was_sent and contract is None and booking.run.status in ShipRun.LOADING:
        messages.tell_contract_gone(booking)
    return True


def _unread(booking) -> None:
    booking.problem = Problem.NONE
    booking.problem_detail = ""
    booking.contract_checked = False
    booking.contents_value = None


def _read(booking, contract, types, prices, names, settings) -> None:
    if contract.items_fetched_at is None or not _known(contract, types):
        _unread(booking)
        return
    value = _value(contract, prices)
    load = rules.loads([booking.run_id]).get(booking.run_id, rules.Load())
    others = load.value
    if booking.finished_at is None:
        others -= booking.held_value
    room = rules.hauler_limit(booking.run.hauler, settings) - others
    problem, detail = _problem(contract, booking, types, value, room, names)
    booking.problem = problem
    booking.problem_detail = detail[:255]
    booking.contract_checked = True
    # One the hauler is told to refuse takes no room.
    booking.contents_value = (
        value if not problem or contract.status in ACCEPTED else None
    )


def _follow_back(booking, contract, types) -> bool:
    """Hauler to pilot."""
    if contract is not None and contract.items_fetched_at is None:
        # Exact ships are known only once it is read; nothing to say yet.
        contract = None
    if contract is None:
        if booking.status == Booking.ON_BOARD:
            return False
        booking.status = Booking.ON_BOARD
        booking.return_contract_id = None
        booking.save(update_fields=["status", "return_contract_id"])
        return True
    is_new = booking.return_contract_id != contract.contract_id
    booking.return_contract_id = contract.contract_id
    # Handed back where they were picked up: the haul is off, not done.
    not_moved = contract.start_location_id == booking.run.origin_id
    if contract.status in ACCEPTED:
        booking.status = Booking.CANCELLED if not_moved else Booking.DELIVERED
        booking.finished_at = contract.date_completed or timezone.now()
        booking.save(
            update_fields=["status", "return_contract_id", "finished_at"]
        )
        return True
    if not is_new:
        return False
    price = int(contract.price or 0)
    wanted = _counts(contract, False)
    wrong = price > booking.fee or bool(wanted)
    booking.status = (
        Booking.ON_BOARD if not_moved or wrong else Booking.RETURNED
    )
    booking.save(update_fields=["status", "return_contract_id"])
    if wrong:
        asks = _names(wanted, types) or f"{price:,} ISK"
        messages.tell_wrong_return(booking, asks)
    elif not not_moved:
        messages.tell_to_accept(booking)
    return True


# Time


def _contracts_read_after(booking, moment) -> bool:
    """Did the site read the hauler's contracts since ``moment``? Stops
    waiting after six hours, for a token that no longer works."""
    ready = moment + ESI_CONTRACT_CACHE
    if timezone.now() > ready + STOP_WAITING_AFTER:
        return True
    return EveCharacterSyncState.objects.filter(
        character=booking.run.character,
        section=CONTRACTS,
        synced_at__gte=ready,
    ).exists()


def drop_unsent() -> int:
    """No contract by the end of the last day to send it, or not accepted
    when the capital arrived: the room is free again."""
    dropped = 0
    waiting = (Booking.BOOKED, Booking.SENT)
    unsent = Q(status=Booking.BOOKED, run__leaves_on__lte=rules.today())
    left_behind = Q(status__in=waiting, run__status=ShipRun.Status.ARRIVED)
    rows = ShipBooking.objects.filter(run__status__in=ShipRun.LIVE).filter(
        unsent | left_behind
    )
    for pk in rows.values_list("pk", flat=True):
        with transaction.atomic():
            rules.locked_settings()
            booking = _rows().get(pk=pk)
            run = booking.run
            if booking.status not in waiting:
                continue
            arrived = run.status == ShipRun.Status.ARRIVED
            if arrived:
                moment = run.arrived_at
            elif booking.status == Booking.BOOKED and (
                run.leaves_on <= rules.today()
            ):
                moment = datetime.combine(run.leaves_on, time.min, tzinfo=UTC)
            else:
                continue
            if not _contracts_read_after(booking, moment):
                continue
            was_sent = booking.status == Booking.SENT
            booking.status = Booking.CANCELLED
            booking.finished_at = timezone.now()
            booking.save(update_fields=["status", "finished_at"])
            if was_sent:
                messages.tell_run_cancelled(run, [booking])
            else:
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
    # A little room isn't worth a message: wait for a twentieth of it.
    if rules.program_room(settings) < max(
        settings.ships_program_limit // 20, 1
    ):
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
    now = timezone.now()
    ShipHaulWait.objects.filter(created_at__lt=now - WAIT_FOR).delete()
    by_route: dict[tuple[int, int], list[ShipHaulWait]] = defaultdict(list)
    for wait in ShipHaulWait.objects.filter(
        origin__isnull=False
    ).select_related("user"):
        if rules.can_see_ships(wait.user):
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
    for route, waits in by_route.items():
        if route in offered or not all(place in names for place in route):
            continue
        key = f"ship-wanted:{route[0]}:{route[1]}"
        # Kept by route, not on the waits: those come and go.
        if not cache_add(
            f"freight:{key}", 1, int(ASK_AGAIN_AFTER.total_seconds())
        ):
            continue
        messages.ask_for_hauler(
            names[route[0]],
            names[route[1]],
            [wait.user_id for wait in waits],
            f"{key}:{now.date().isoformat()}",
        )
