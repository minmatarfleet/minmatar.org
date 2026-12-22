"""Signing up for a fleet in one press ("I'm coming").

The press signs up the characters the pilot brought to their last fleet of
this kind, each in the ship it flew there: the last fleet on the same
doctrine, else the last fleet with a ship on this fleet's list. A pilot with
no such fleet comes on their main, in the doctrine's main ship.

A fleet with no ships takes sign-ups too (``EveFleetComing``); when its FC
picks ships, those pilots get one Discord DM
(``fleets.tasks.notify_ships_picked``).
"""

from dataclasses import dataclass, field
from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from app.links import fleet_url
from applications.l3arn import is_academy
from eveonline.helpers.characters import (
    user_characters,
    user_primary_character,
)
from eveonline.killmail_classes import CAPSULE_TYPE_IDS
from fittings.fleet_role import FleetRole
from fleets.helpers.composition import academy_keys, fleet_composition
from fleets.helpers.ship_suggestions import HISTORY_DAYS
from fleets.helpers.viewer_fit import viewer_fits
from notifications.service import notify_users
from notifications.types.fleets import FLEET_SHIPS_PICKED

# The FC adds ships one at a time: the DM waits for them to finish.
SHIPS_PICKED_DELAY_SECONDS = 120


@dataclass
class ComingPlan:
    """What one press signs up."""

    picks: list = field(default_factory=list)  # [(character, entry)]
    # The picks are from the pilot's last fleet on this doctrine.
    same_doctrine: bool = False
    # character_id -> entry keys it has flown, the latest first.
    flown: dict = field(default_factory=dict)


def _flights(fleet, character_ids, hulls: set[int]) -> list[tuple]:
    """(join time, fleet id, same doctrine, character id, hull) of every past
    fleet a character finished in one of these hulls, the latest first."""
    # pylint: disable=import-outside-toplevel
    from fleets.models import (
        EveFleetInstanceMember,
        EveFleetInstanceMemberShipSnapshot,
    )

    members = list(
        EveFleetInstanceMember.objects.filter(
            character_id__in=character_ids,
            join_time__gte=timezone.now() - timedelta(days=HISTORY_DAYS),
        )
        .exclude(eve_fleet_instance__eve_fleet_id=fleet.id)
        .order_by("-join_time", "-id")
        .values_list(
            "id",
            "join_time",
            "eve_fleet_instance__eve_fleet_id",
            "eve_fleet_instance__eve_fleet__doctrine_id",
            "character_id",
            "ship_type_id",
        )
    )
    # A pilot who was podded flew the ship before the pod.
    podded = [row[0] for row in members if row[5] in CAPSULE_TYPE_IDS]
    before_pod = dict(
        EveFleetInstanceMemberShipSnapshot.objects.filter(member_id__in=podded)
        .exclude(ship_type_id__in=CAPSULE_TYPE_IDS)
        .order_by("created_at", "id")
        .values_list("member_id", "ship_type_id")
    )
    flights = []
    for (
        member_id,
        joined,
        fleet_id,
        doctrine_id,
        character_id,
        hull,
    ) in members:
        hull = before_pod.get(member_id, hull)
        if hull in hulls:
            same = bool(fleet.doctrine_id and doctrine_id == fleet.doctrine_id)
            flights.append((joined, fleet_id, same, character_id, hull))
    return flights


def _last_picked_fits(fleet, character_ids) -> dict[int, list[int]]:
    """Catalog fits each character signed up in before, the latest first:
    which fit it means when the list has two on one hull."""
    # pylint: disable=import-outside-toplevel
    from fleets.models import EveFleetShipVolunteer

    fits: dict[int, list[int]] = {}
    for character_id, fitting_id in (
        EveFleetShipVolunteer.objects.filter(
            character_id__in=character_ids,
            fitting_id__isnull=False,
            eve_fleet__start_time__gte=timezone.now()
            - timedelta(days=HISTORY_DAYS),
        )
        .exclude(eve_fleet_id=fleet.id)
        .order_by("-eve_fleet__start_time", "-id")
        .values_list("character_id", "fitting_id")
    ):
        fits.setdefault(character_id, []).append(fitting_id)
    return fits


def _first_ship(user, composition):
    """What a pilot with no history brings: an Academy pilot an Academy
    ship, anyone else the doctrine's main ship, then a ship the FC added.
    Never a capital or an alt's ship."""
    fits = viewer_fits(user, composition)
    academy = is_academy(user)
    ships = [
        entry
        for entry in composition
        if entry.doctrine_role
        or (entry.source != "doctrine" and not entry.capital_class)
    ]
    return min(
        ships,
        key=lambda entry: (
            fits.get(entry.key, "open") != "open",
            not entry.doctrine_role,
            entry.is_academy != academy,
            not entry.main_ship,
            entry.doctrine_role != FleetRole.DAMAGE,
        ),
        default=None,
    )


def _main_of(user, characters: dict):
    """The pilot's main, or any character of theirs when none is set."""
    main = user_primary_character(user)
    if main is None or main.character_id not in characters:
        return next(iter(characters.values()))
    return main


def _planned_ships(flights, fleet_id: int) -> dict[int, int]:
    """The hull each character flew in one fleet, their latest there."""
    ships: dict[int, int] = {}
    for _, flown_fleet_id, _, character_id, hull in flights:
        if flown_fleet_id == fleet_id:
            ships.setdefault(character_id, hull)
    return ships


def coming_plan(fleet, user) -> ComingPlan:
    """What "I'm coming" signs this pilot up with on this fleet."""
    composition = fleet_composition(fleet)
    if not is_academy(user):
        blocked = academy_keys(composition)
        composition = [e for e in composition if e.key not in blocked]
    characters = {c.character_id: c for c in user_characters(user)}
    if not composition or not characters:
        return ComingPlan()

    by_hull: dict[int, list] = {}
    for entry in composition:
        by_hull.setdefault(entry.ship_id, []).append(entry)
    flights = _flights(fleet, list(characters), set(by_hull))
    fits = _last_picked_fits(fleet, list(characters)) if flights else {}

    def entry_for(character_id, hull):
        entries = by_hull[hull]
        by_fit = {entry.fitting_id: entry for entry in entries}
        for fitting_id in fits.get(character_id, []):
            if fitting_id in by_fit:
                return by_fit[fitting_id]
        return entries[0]

    plan = ComingPlan()
    for _, _, _, character_id, hull in flights:
        keys = plan.flown.setdefault(character_id, [])
        key = entry_for(character_id, hull).key
        if key not in keys:
            keys.append(key)

    main = _main_of(user, characters)
    last = next((f for f in flights if f[2]), flights[0] if flights else None)
    if last:
        plan.same_doctrine = last[2]
        plan.picks = [
            (characters[character_id], entry_for(character_id, hull))
            for character_id, hull in _planned_ships(flights, last[1]).items()
        ]
        # The main first, then by name.
        plan.picks.sort(
            key=lambda pick: (
                pick[0].character_id != main.character_id,
                pick[0].character_name.lower(),
            )
        )
        return plan

    ship = _first_ship(user, composition)
    if ship:
        plan.picks = [(main, ship)]
    return plan


def forget_coming(fleet, user) -> None:
    """The pilot has a ship now, or isn't coming."""
    # pylint: disable=import-outside-toplevel
    from fleets.models import EveFleetComing

    EveFleetComing.objects.filter(eve_fleet=fleet, user=user).delete()


def waiting_users(fleet):
    """Pilots who are coming and have no ship yet."""
    return User.objects.filter(
        fleets_coming__eve_fleet=fleet, is_active=True
    ).order_by("fleets_coming__id")


def queue_ships_picked(fleet) -> None:
    """After the FC changes the fleet's ships: tell the pilots waiting."""
    # pylint: disable=import-outside-toplevel
    from discord.outbox import on_commit_enqueue
    from fleets.tasks import notify_ships_picked

    if waiting_users(fleet).exists():
        on_commit_enqueue(
            notify_ships_picked,
            (fleet.id,),
            context=f"fleet {fleet.id} ships picked",
            countdown=SHIPS_PICKED_DELAY_SECONDS,
        )


def notify_waiting(fleet) -> int:
    """DM each pilot still without a ship, at most once per fleet."""
    if fleet.status in ("complete", "cancelled"):
        return 0
    users = list(waiting_users(fleet))
    if not users or not fleet_composition(fleet):
        return 0
    deliveries = notify_users(
        users,
        FLEET_SHIPS_PICKED.key,
        {
            "fleet_id": fleet.id,
            "title": fleet.objective or f"Fleet {fleet.id}",
            "start": fleet.start_time.strftime("%a %d %b, %H:%M EVE"),
            "url": fleet_url(fleet.id),
        },
        idempotency_key=f"{FLEET_SHIPS_PICKED.key}:{fleet.id}",
        stagger_rate_limited_channels=True,
    )
    return len(deliveries)
