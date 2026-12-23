"""The "Ship haulers" section of the Freight settings page."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from django.db.models import Count, Q
from django.utils import timezone
from pydantic import BaseModel

from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import (
    characters_by_user,
    primary_characters_for_users,
)
from eveonline.models import EveCharacterCorporationHistory
from fleets.models import EveFleetInstanceMember
from freight.models import (
    FreightSettings,
    ShipBooking,
    ShipHauler,
    ShipRun,
)
from freight.ships import rules

FLEET_DAYS = 90


class ShipSettings(BaseModel):
    hauler_limit: int
    program_limit: int
    fee_per_m3: int
    deliver_days: int


class HaulerCheck(BaseModel):
    """An offer a freight manager says yes or no to."""

    user_id: int
    character_id: int
    character_name: str
    origin: str
    destination: str
    ship_name: str
    leaves_on: date
    # Days since they last joined the alliance; empty when not known.
    alliance_days: Optional[int] = None
    fleets: int
    capitals: list[str]
    delivered: int


class LoadedShips(BaseModel):
    """One pilot's ships on board, for a manager to end by hand."""

    booking_id: int
    character_name: str
    ships: list[str]


class HaulerRow(BaseModel):
    user_id: int
    character_id: int
    character_name: str
    limit: int
    value: int
    delivered: int
    days_late: int
    # Removed, but pilots' ships are still on board.
    removed: bool = False
    on_board: list[LoadedShips] = []


class ShipHaulingOverview(BaseModel):
    settings: ShipSettings
    on_the_way: int
    checks: list[HaulerCheck]
    haulers: list[HaulerRow]


def ship_settings(row: FreightSettings) -> ShipSettings:
    return ShipSettings(
        hauler_limit=row.ships_hauler_limit,
        program_limit=row.ships_program_limit,
        fee_per_m3=row.ships_fee_per_m3,
        deliver_days=row.ships_deliver_days,
    )


def _alliance_days(character) -> int | None:
    """Days in our alliance without a break, by the corporation history."""
    if character is None:
        return None
    since = None
    for alliance_id, start in (
        EveCharacterCorporationHistory.objects.filter(character=character)
        .order_by("-start_date", "-record_id")
        .values_list("alliance_id", "start_date")
    ):
        if alliance_id not in FL33T_MEMBER_ALLIANCE_IDS:
            break
        since = start
    return (timezone.now() - since).days if since else None


def _fleets(character_ids) -> int:
    return (
        EveFleetInstanceMember.objects.filter(
            character_id__in=list(character_ids),
            join_time__gte=timezone.now() - timedelta(days=FLEET_DAYS),
        ).aggregate(total=Count("eve_fleet_instance", distinct=True))["total"]
        or 0
    )


def _check(hauler, run, main, delivered, names) -> HaulerCheck:
    owned = characters_by_user([hauler.user_id]).get(hauler.user_id, set())

    def label(location) -> str:
        place = names.get(location.location_id)
        return place.name if place else location.solar_system_name

    return HaulerCheck(
        user_id=hauler.user_id,
        character_id=run.character.character_id,
        character_name=run.character.character_name,
        origin=label(run.origin),
        destination=label(run.destination),
        ship_name=run.ship_name,
        leaves_on=run.leaves_on,
        alliance_days=_alliance_days(main or run.character),
        fleets=_fleets(owned),
        capitals=sorted(
            {capital.name for capital in rules.pilot_capitals(hauler.user)}
        ),
        delivered=delivered.get(hauler.pk, 0),
    )


def _late(settings) -> dict[int, int]:
    """Hauler -> days their latest ships are overdue."""
    today = rules.today()
    late: dict[int, int] = {}
    for hauler_id, leaves_on in ShipBooking.objects.filter(
        status=ShipBooking.Status.ON_BOARD
    ).values_list("run__hauler_id", "run__leaves_on"):
        due = leaves_on + timedelta(days=settings.ships_deliver_days)
        days = (today - due).days
        if days > 0:
            late[hauler_id] = max(late.get(hauler_id, 0), days)
    return late


def _on_board() -> dict[int, list[LoadedShips]]:
    """Hauler -> the ships they have with them."""
    out: dict[int, list[LoadedShips]] = defaultdict(list)
    for booking in (
        ShipBooking.objects.filter(status__in=ShipBooking.WITH_HAULER)
        .select_related("run", "character")
        .prefetch_related("items")
        .order_by("accepted_at", "pk")
    ):
        out[booking.run.hauler_id].append(
            LoadedShips(
                booking_id=booking.pk,
                character_name=booking.character.character_name,
                ships=[item.name for item in booking.items.all()],
            )
        )
    return dict(out)


def overview() -> ShipHaulingOverview:
    settings = FreightSettings.load()
    on_board = _on_board()
    haulers = list(
        ShipHauler.objects.filter(
            Q(
                status__in=(
                    ShipHauler.Status.CHECKING,
                    ShipHauler.Status.APPROVED,
                )
            )
            | Q(status=ShipHauler.Status.REMOVED, pk__in=on_board)
        ).select_related("user")
    )
    mains = primary_characters_for_users([h.user_id for h in haulers])
    delivered = rules.delivered_counts([hauler.pk for hauler in haulers])
    runs = {
        run.hauler_id: run
        for run in ShipRun.objects.filter(
            hauler__in=haulers, status__in=ShipRun.LIVE
        ).select_related("character", "origin", "destination")
    }
    loads = rules.loads([run.pk for run in runs.values()])
    late = _late(settings)
    names = rules.places()
    checks, rows = [], []
    for hauler in haulers:
        run = runs.get(hauler.pk)
        main = mains.get(hauler.user_id)
        if hauler.status == ShipHauler.Status.CHECKING:
            # An offer they cancelled leaves nothing to check.
            if run is not None:
                checks.append(_check(hauler, run, main, delivered, names))
            continue
        rows.append(
            HaulerRow(
                user_id=hauler.user_id,
                character_id=main.character_id if main else 0,
                character_name=(
                    main.character_name if main else hauler.user.username
                ),
                limit=rules.hauler_limit(hauler, settings),
                value=(loads.get(run.pk, rules.Load()).value if run else 0),
                delivered=delivered.get(hauler.pk, 0),
                days_late=late.get(hauler.pk, 0),
                removed=hauler.status == ShipHauler.Status.REMOVED,
                on_board=on_board.get(hauler.pk, []),
            )
        )
    rows.sort(key=lambda row: (-row.days_late, row.character_name.lower()))
    return ShipHaulingOverview(
        settings=ship_settings(settings),
        on_the_way=rules.value_on_the_way(),
        checks=checks,
        haulers=rows,
    )
