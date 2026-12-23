"""/{fleet_id}/coming — sign up for a fleet in one press, or back out."""

from collections import Counter

from django.contrib.auth.models import User
from django.db import transaction

from app.errors import ErrorResponse
from applications.l3arn import is_academy
from authentication import AuthBearer
from eveonline.helpers.characters import user_characters
from eveonline.helpers.characters.identity import primary_characters_for_users
from fleets.endpoints.fleet.put_fleet_my_ship_volunteers import (
    set_my_ship_volunteers,
)
from fleets.endpoints.helpers import (
    _fleet_authorized,
    sees_all_volunteers,
    try_refresh_active_fleet_motd,
)
from fleets.endpoints.schemas import (
    FleetComingCharacter,
    FleetComingPick,
    FleetComingResponse,
    FleetWaitingPilot,
    SetMyShipVolunteersRequest,
    ShipSelection,
)
from fleets.helpers.coming import coming_plan, forget_coming, waiting_users
from fleets.helpers.fleet_window import forget_fleet_window
from fleets.helpers.private_fleets import (
    PrivateFleetError,
    say_in,
    sit_out,
    sync_answer_from_ships,
)
from fleets.models import (
    EveFleet,
    EveFleetComing,
    EveFleetInvite,
    EveFleetShipVolunteer,
)

PATH = "/{fleet_id}/coming"
CLOSED = ("complete", "cancelled")


def my_volunteers(fleet, user):
    return EveFleetShipVolunteer.objects.filter(
        eve_fleet=fleet,
        character_id__in=[c.character_id for c in user_characters(user)],
    )


def _response(user, fleet) -> FleetComingResponse:
    volunteers = list(
        EveFleetShipVolunteer.objects.filter(eve_fleet=fleet)
        .select_related("fitting", "fleet_fitting")
        .order_by("id")
    )
    ships = {v.character_id: v for v in volunteers}
    plan = coming_plan(fleet, user)
    characters = []
    for character in user_characters(user):
        ship = ships.get(character.character_id)
        characters.append(
            FleetComingCharacter(
                character_id=character.character_id,
                character_name=character.character_name,
                key=ship.target_key if ship else None,
                ship_id=ship.target_ship_id if ship else None,
                ship_name=ship.target_name if ship else None,
                flown=plan.flown.get(character.character_id, []),
            )
        )
    planned = {c.character_id: i for i, (c, _) in enumerate(plan.picks)}
    # Who is coming, then who would be, then who flies with us.
    characters.sort(
        key=lambda c: (
            c.key is None,
            planned.get(c.character_id, len(planned)),
            not c.flown,
            c.character_name.lower(),
        )
    )
    waiting = list(waiting_users(fleet))
    mains = (
        primary_characters_for_users([pilot.id for pilot in waiting])
        if sees_all_volunteers(user, fleet)
        else {}
    )
    return FleetComingResponse(
        coming=any(c.key for c in characters)
        or any(pilot.id == user.id for pilot in waiting),
        plan=[
            FleetComingPick(
                character_id=character.character_id,
                character_name=character.character_name,
                key=entry.key,
            )
            for character, entry in plan.picks
        ],
        plan_same_doctrine=plan.same_doctrine,
        can_fly_academy=is_academy(user),
        characters=characters,
        counts=dict(Counter(v.target_key for v in volunteers)),
        waiting_count=len(waiting),
        waiting=[
            FleetWaitingPilot(
                character_id=mains[pilot.id].character_id,
                character_name=mains[pilot.id].character_name,
            )
            for pilot in waiting
            if pilot.id in mains
        ],
    )


def _fleet_for(request, fleet_id: int):
    """The fleet, or the refusal to answer with."""
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if not fleet:
        return None, (404, None)
    if not _fleet_authorized(request, fleet):
        return None, (403, None)
    return fleet, None


def get_fleet_coming(request, fleet_id: int):
    fleet, refused = _fleet_for(request, fleet_id)
    if refused:
        return refused
    return 200, _response(request.user, fleet)


def _come_without_ship(user, fleet) -> None:
    EveFleetComing.objects.get_or_create(eve_fleet=fleet, user=user)
    invite = EveFleetInvite.objects.filter(eve_fleet=fleet, user=user).first()
    if invite:
        try:
            say_in(invite)
        except PrivateFleetError:
            pass  # The fleet is running: there is no answer left to give.


def sign_up(request, fleet):
    """One press of "I'm coming" by ``request.user``, who may see the fleet:
    None, or the refusal to answer with. The fleet's Discord ping signs up
    here too (fleet_coming_discord)."""
    if fleet.status in CLOSED:
        return 400, ErrorResponse(detail="This fleet is over")
    if not user_characters(request.user):
        return 400, ErrorResponse(detail="Add a character first")
    with transaction.atomic():
        # A double press waits here, then finds the ships of the first.
        User.objects.select_for_update().get(id=request.user.id)
        if not my_volunteers(fleet, request.user).exists():
            plan = coming_plan(fleet, request.user)
            if plan.picks:
                status, body = set_my_ship_volunteers(
                    request,
                    fleet.id,
                    SetMyShipVolunteersRequest(
                        selections=[
                            ShipSelection(
                                character_id=character.character_id,
                                fitting_id=entry.fitting_id,
                                fleet_fitting_id=(
                                    None
                                    if entry.fitting_id
                                    else entry.fleet_fitting_id
                                ),
                            )
                            for character, entry in plan.picks
                        ]
                    ),
                )
                if status != 200:
                    return status, body
            else:
                _come_without_ship(request.user, fleet)
    return None


def post_fleet_coming(request, fleet_id: int):
    fleet, refused = _fleet_for(request, fleet_id)
    if refused:
        return refused
    refused = sign_up(request, fleet)
    if refused:
        return refused
    return 200, _response(request.user, fleet)


def delete_fleet_coming(request, fleet_id: int):
    fleet, refused = _fleet_for(request, fleet_id)
    if refused:
        return refused
    forget_coming(fleet, request.user)
    invite = EveFleetInvite.objects.filter(
        eve_fleet=fleet, user=request.user
    ).first()
    try:
        if invite:
            sit_out(invite)
    except PrivateFleetError:
        invite = None  # Already running: only the ships go.
    if not invite:
        my_volunteers(fleet, request.user).delete()
        sync_answer_from_ships(fleet, request.user.pk)
    forget_fleet_window(fleet.id)
    # Cynos in the MOTD come from ship volunteers.
    try_refresh_active_fleet_motd(fleet)
    return 200, _response(request.user, fleet)


ROUTES = (
    (
        "get",
        PATH,
        {
            "auth": AuthBearer(),
            "response": {200: FleetComingResponse, 403: None, 404: None},
            "description": (
                "What the caller brings to this fleet, what one press of "
                "I'm coming would sign up (the characters and ships of "
                "their last fleet of this kind), and how many are coming "
                "in each ship."
            ),
        },
        get_fleet_coming,
    ),
    (
        "post",
        PATH,
        {
            "auth": AuthBearer(),
            "response": {
                200: FleetComingResponse,
                400: ErrorResponse,
                403: None,
                404: None,
            },
            "description": (
                "Sign up in one press: the plan of GET. Changes nothing "
                "when the caller already has a ship here. A fleet with no "
                "ships yet notes that they're coming, and they get a "
                "Discord DM when its FC picks ships."
            ),
        },
        post_fleet_coming,
    ),
    (
        "delete",
        PATH,
        {
            "auth": AuthBearer(),
            "response": {200: FleetComingResponse, 403: None, 404: None},
            "description": (
                "Not coming after all: takes every one of the caller's "
                "ships off the fleet. An invited pilot is sitting out."
            ),
        },
        delete_fleet_coming,
    ),
)
