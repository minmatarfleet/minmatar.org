"""The direct messages and the capitals channel post about moving ships."""

from __future__ import annotations

import logging

from django.contrib.auth.models import User

from app.links import site_url
from discord.forwarding.lookup import channel_for
from discord.forwarding.matching import Event
from discord.outbox import on_commit_enqueue, queue_channel_message
from freight.models import FREIGHT_TRIBE_GROUP_CODE, ShipBooking, ShipRun
from freight.ships.rules import (
    FEATURE,
    Place,
    capital_owner_ids,
    contract_title,
    pilots_given_ships,
    places,
    send_by,
)
from groups.helpers.feature_access import feature_configured
from notifications.discord_buttons import link_button_components
from notifications.discord_format import escape_markdown
from notifications.service import notify_users
from tribes.helpers.publishing import group_role_id
from tribes.models import TribeGroup, TribeGroupChief

logger = logging.getLogger(__name__)

SHIPS_URL = "/market/freight/ships/"
RUN_URL = "/market/freight/ships/#ship-run"
OFFER_URL = "/market/freight/ships/?offer=1"
SETTINGS_URL = "/market/freight/routes/?section=ships"
MOVING = "freight.ships.moving"
RUN = "freight.ships.run"
WANTED = "freight.ships.wanted"
CHECK = "freight.ships.check"
CAPITAL_GROUPS = ("capitals.carriers", "capitals.dreads", "capitals.faxes")


def day(value) -> str:
    """ "Sun, Dec 27"."""
    return f"{value:%a, %b} {value.day}"


def _send(users, kind, title, body, button, url, key) -> None:
    users = [user for user in users if user is not None]
    if not users:
        return
    notify_users(
        users,
        kind,
        {
            "title": title,
            "body": body,
            "button": button,
            "url": site_url(url),
        },
        idempotency_key=key,
        stagger_rate_limited_channels=len(users) > 1,
    )


def place_name(location) -> str:
    """What the page calls a run's place, also after it left the list."""
    place = places().get(location.location_id)
    return place.name if place else location.solar_system_name


def tell_booked(booking: ShipBooking) -> None:
    run = booking.run
    ships = "\n".join(item.name for item in booking.items.all())
    _send(
        [run.hauler.user],
        RUN,
        f"{booking.character.character_name} booked your run to "
        f"{place_name(run.destination)}",
        ships,
        "Open your run",
        RUN_URL,
        f"ship-booked:{booking.pk}",
    )


def tell_to_accept(booking: ShipBooking) -> None:
    """The hauler sent the contract back at the destination."""
    run = booking.run
    _send(
        [booking.pilot],
        MOVING,
        f"Your ships are in {place_name(run.destination)}",
        "Accept the contract from "
        f"**{escape_markdown(run.character.character_name)}** and pay "
        f"**{booking.fee:,} ISK**.",
        "Show your ships",
        SHIPS_URL,
        f"ship-return:{booking.pk}:{booking.return_contract_id}",
    )


def tell_send_again(booking: ShipBooking) -> None:
    run = booking.run
    title = contract_title(
        booking.character.character_name, place_name(run.destination)
    )
    _send(
        [booking.pilot],
        MOVING,
        "Send your ship contract again",
        f"**{escape_markdown(run.character.character_name)}** can't accept "
        f'the one you sent. Cancel it and send "{escape_markdown(title)}" '
        "with only what you booked.",
        "Show the contract",
        SHIPS_URL,
        f"ship-again:{booking.pk}:{booking.contract_id}",
    )


def tell_contract_gone(booking: ShipBooking) -> None:
    run = booking.run
    _send(
        [booking.pilot],
        MOVING,
        "Send your ship contract again",
        "Your contract to "
        f"**{escape_markdown(run.character.character_name)}** expired or "
        f"was taken back. Send a new one by {day(send_by(run))}.",
        "Show the contract",
        SHIPS_URL,
        None,
    )


def tell_pilot_cancelled(booking: ShipBooking) -> None:
    run = booking.run
    name = booking.character.character_name
    _send(
        [run.hauler.user],
        RUN,
        f"{name} cancelled their booking",
        "Don't accept their contract.",
        "Open your run",
        RUN_URL,
        f"ship-pilot-cancelled:{booking.pk}",
    )


def tell_wrong_return(booking: ShipBooking, asks: str) -> None:
    """The contract back asks for more than the pilot agreed to."""
    name = booking.character.character_name
    _send(
        [booking.run.hauler.user],
        RUN,
        f"Send {name}'s contract again",
        f"It asks {asks}. It should ask **{booking.fee:,} ISK**.",
        "Open your run",
        RUN_URL,
        f"ship-wrong-return:{booking.pk}:{booking.return_contract_id}",
    )


def tell_ended(booking: ShipBooking) -> None:
    _send(
        [booking.pilot],
        MOVING,
        "Your haul was ended",
        "A freight manager ended it. Open a help ticket if you don't have "
        "your ships.",
        "Open Ships",
        SHIPS_URL,
        f"ship-ended:{booking.pk}",
    )


def tell_not_sent(booking: ShipBooking) -> None:
    run = booking.run
    _send(
        [booking.pilot],
        MOVING,
        "Your ships aren't on the run",
        "We found no contract from you by "
        f"{day(send_by(run))}, so your place to "
        f"{place_name(run.destination)} is free again.",
        "Book another run",
        SHIPS_URL,
        f"ship-not-sent:{booking.pk}",
    )


def tell_run_cancelled(run: ShipRun, bookings) -> None:
    for booking in bookings:
        _send(
            [booking.pilot],
            MOVING,
            f"Your run to {place_name(run.destination)} is cancelled",
            "Cancel your contract to "
            f"**{escape_markdown(run.character.character_name)}** and pick "
            "another hauler.",
            "Pick a hauler",
            SHIPS_URL,
            f"ship-run-cancelled:{booking.pk}",
        )


def tell_run_moved(run: ShipRun, bookings) -> None:
    for booking in bookings:
        _send(
            [booking.pilot],
            MOVING,
            f"Your run to {place_name(run.destination)} leaves "
            f"{day(run.leaves_on)}",
            f"**{escape_markdown(run.character.character_name)}** changed "
            "the day.",
            "Show your ships",
            SHIPS_URL,
            # No key: a day changed there and back is two messages.
            None,
        )


def tell_checked(run: ShipRun | None, user, approved: bool, key: str) -> None:
    if approved:
        title = "Your offer to haul is approved"
        body = "Pilots can book your run now."
    else:
        title = "Your offer to haul was declined"
        body = "Ask in a help ticket if you want to know why."
    _send(
        [user],
        RUN,
        title,
        body,
        "Open your run" if approved and run else "Open Ships",
        RUN_URL if approved and run else SHIPS_URL,
        key,
    )


def tell_managers(run: ShipRun) -> None:
    """A first offer waits for a freight manager."""
    chiefs = {
        chief.user_id: chief.user
        for chief in TribeGroupChief.objects.filter(
            tribe_group__code=FREIGHT_TRIBE_GROUP_CODE, user__isnull=False
        ).select_related("user")
    }
    _send(
        list(chiefs.values()),
        CHECK,
        "New ship hauler to check",
        f"**{escape_markdown(run.character.character_name)}** offers a "
        f"{run.ship_name} from {place_name(run.origin)} to "
        f"{place_name(run.destination)}.",
        "Check the offer",
        SETTINGS_URL,
        f"ship-offer:{run.pk}",
    )


def tell_route_open(run: ShipRun, users) -> None:
    _send(
        users,
        MOVING,
        f"A hauler is heading to {place_name(run.destination)}",
        f"**{escape_markdown(run.character.character_name)}** leaves "
        f"{day(run.leaves_on)}.",
        "Book this haul",
        SHIPS_URL,
        f"ship-route-open:{run.pk}",
    )


def tell_room(users, key: str) -> None:
    _send(
        users,
        MOVING,
        "There's room to move your ships",
        "You can book a hauler again.",
        "Move your ships",
        SHIPS_URL,
        key,
    )


def _post_request(title: str, body: str, key: str) -> None:
    channel = channel_for(Event.SHIP_HAUL_REQUEST)
    if channel is None:
        logger.warning("No channel for ship haul requests: %s", title)
        return
    roles = [
        role_id
        for group in TribeGroup.objects.filter(code__in=CAPITAL_GROUPS)
        if (role_id := group_role_id(group))
    ]
    mentions = " ".join(f"<@&{role_id}>" for role_id in roles)
    queue_channel_message(
        channel[0],
        payload={
            "content": f"{mentions}\n**{title}**\n{body}".strip(),
            "allowed_mentions": {"parse": [], "roles": roles},
            "components": link_button_components(
                "Offer to haul", site_url(OFFER_URL)
            ),
        },
        context=f"ship haul request {key}",
    )


def ask_for_hauler(
    origin: Place, destination: Place, waiting: list[int], key: str
) -> None:
    """Ask capital pilots to take a route: in the capitals channel once
    everyone can see Ships, by direct message to the testers
    before that, so the channel never names a page most can't open."""
    count = len(waiting)
    pilots = "1 pilot is" if count == 1 else f"{count} pilots are"
    title = f"Ships to move: {origin.name} to {destination.name}"
    body = f"{pilots} waiting for a hauler."
    # Wired to an affiliation: out of testing.
    if feature_configured(FEATURE):
        _post_request(title, body, key)
        return
    owners = capital_owner_ids(pilots_given_ships() - set(waiting))
    _send(
        list(User.objects.filter(pk__in=owners)),
        WANTED,
        title,
        body,
        "Offer to haul",
        OFFER_URL,
        key,
    )


def open_ticket(booking: ShipBooking) -> None:
    # Celery tasks import this package.
    # pylint: disable=import-outside-toplevel
    from freight.tasks import open_ship_haul_ticket

    on_commit_enqueue(
        open_ship_haul_ticket, (booking.pk,), f"ship booking {booking.pk}"
    )
