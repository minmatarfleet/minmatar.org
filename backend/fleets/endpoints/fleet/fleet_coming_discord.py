"""POST /{fleet_id}/discord-coming — I'm coming on the fleet's Discord ping.

The bot calls it for the Discord user who pressed the button and shows them
the answer privately. Every answer a pilot can act on is a 200 with the words
and a link; an error is only for a caller who isn't the bot, or a deleted
fleet.
"""

from types import SimpleNamespace

from django.utils import timezone

from app.errors import ErrorResponse
from app.links import account_url, fleet_url
from authentication import AuthBearer, is_service_account
from discord.models import DiscordUser
from eveonline.helpers.characters import user_characters
from fleets.endpoints.fleet.fleet_coming import (
    CLOSED,
    my_volunteers,
    sign_up,
)
from fleets.endpoints.helpers import _fleet_authorized
from fleets.endpoints.schemas import (
    FleetComingDiscordReply,
    FleetComingDiscordRequest,
)
from fleets.models import EveFleet

PATH = "/{fleet_id}/discord-coming"

NOT_LINKED = (
    "Your Discord isn't linked to an account on our site yet. Sign in there "
    "with Discord, add your character, then press I'm coming again."
)
NO_CHARACTER = (
    "Your account has no character yet. Add one, then press I'm coming again."
)
NO_ACCESS = (
    "Your account can't see this fleet, so you're not signed up. Check that "
    "your main is on your account and in the right corporation, or ask the "
    "FC."
)
OVER = "This fleet is over."
YOU_ARE_THE_FC = (
    "You're the FC, so everyone knows you're coming. Pick your ship on the "
    "fleet page."
)
NO_SHIPS_YET = (
    "The FC hasn't picked ships yet. We'll message you on Discord when they "
    "do."
)
FAILED = "Couldn't sign you up. Sign up on the fleet page instead."


def _reply(message: str, label: str, url: str):
    return 200, FleetComingDiscordReply(
        message=message, link_label=label, link_url=url
    )


def _signed_up(fleet, pilot):
    message = f"You're coming to **{fleet.objective or f'Fleet {fleet.id}'}**"
    if fleet.status == "pending" and fleet.start_time > timezone.now():
        message += f", <t:{int(fleet.start_time.timestamp())}:R>"
    message += "."
    ships = my_volunteers(fleet, pilot).select_related(
        "fitting", "fleet_fitting"
    )
    names = {c.character_id: c.character_name for c in user_characters(pilot)}
    lines = [
        f"**{names[ship.character_id]}**: {ship.target_name}"
        for ship in ships.order_by("id")
    ]
    if not lines:
        return _reply(
            f"{message} {NO_SHIPS_YET}", "Open the fleet", fleet_url(fleet.id)
        )
    return _reply(
        "\n".join([message, *lines]),
        "Change your ship" if len(lines) == 1 else "Change your ships",
        fleet_url(fleet.id),
    )


def post_fleet_discord_coming(
    request, fleet_id: int, payload: FleetComingDiscordRequest
):
    discord_user = (
        DiscordUser.objects.select_related("user")
        .filter(id=payload.discord_user_id)
        .first()
    )
    pilot = discord_user.user if discord_user else None
    if request.user != pilot and not is_service_account(request.user):
        return 403, ErrorResponse(detail="Not authorized.")
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if fleet is None:
        return 404, ErrorResponse(detail="This fleet was deleted.")
    if pilot is None:
        return _reply(NOT_LINKED, "Sign in", account_url())
    if not user_characters(pilot):
        return _reply(NO_CHARACTER, "Add a character", account_url())
    as_pilot = SimpleNamespace(user=pilot)
    if not _fleet_authorized(as_pilot, fleet):
        return _reply(NO_ACCESS, "Open your account", account_url())
    if fleet.status in CLOSED:
        return _reply(OVER, "View the fleet", fleet_url(fleet.id, ended=True))
    if fleet.created_by_id == pilot.id:
        # As on the fleet page: the FC has no I'm coming.
        return _reply(YOU_ARE_THE_FC, "Open the fleet", fleet_url(fleet.id))
    if sign_up(as_pilot, fleet):
        return _reply(FAILED, "Open the fleet", fleet_url(fleet.id))
    return _signed_up(fleet, pilot)


ROUTES = (
    (
        "post",
        PATH,
        {
            "auth": AuthBearer(),
            "response": {
                200: FleetComingDiscordReply,
                403: ErrorResponse,
                404: ErrorResponse,
            },
            "description": (
                "I'm coming from the fleet's Discord ping (bot): signs up "
                "the Discord user who pressed it as POST "
                "/{fleet_id}/coming does, and returns the private reply "
                "to show them."
            ),
        },
        post_fleet_discord_coming,
    ),
)
