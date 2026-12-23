"""The help ticket of a haul that went wrong, with everything filled in.

Each step saves what it did before the next, so a retry carries on instead
of opening a second thread (``industry/helpers/lp_purchase_discord.py`` does
the same for LP orders).
"""

from __future__ import annotations

import logging
import re

import requests

from discord.client import DiscordClient
from discord.models import DiscordUser
from freight.models import (
    FREIGHT_TRIBE_GROUP_CODE,
    FreightSettings,
    ShipBooking,
)
from freight.ships.messages import day, place_name
from freight.ships.rules import due_on, today
from help_tickets.helpers.panel import category_discord_ids
from help_tickets.models import (
    HelpRequestCategory,
    HelpTicket,
    HelpTicketPanel,
)
from notifications.discord_format import escape_markdown

logger = logging.getLogger(__name__)
discord = DiscordClient()

FLEET_RED = 0xBA3920


def help_category() -> HelpRequestCategory | None:
    """The freighters' own topic in #help."""
    return HelpRequestCategory.objects.filter(
        tribe_group__code=FREIGHT_TRIBE_GROUP_CODE, is_active=True
    ).first()


def ticket_url(booking: ShipBooking) -> str:
    if not booking.ticket or not booking.ticket_message_id:
        return ""
    return (
        f"https://discord.com/channels/{discord.guild_id}/"
        f"{booking.ticket.thread_id}"
    )


def booking_lines(booking: ShipBooking) -> list[str]:
    run = booking.run
    due = due_on(run, FreightSettings.load())
    late = (today() - due).days
    return [
        *(f"{item.name}: {item.value:,} ISK" for item in booking.items.all()),
        "",
        f"From {place_name(run.origin)} to {place_name(run.destination)}",
        f"Hauler: {escape_markdown(run.character.character_name)} "
        f"({run.ship_name})",
        f"Left: {day(run.leaves_on)}. Due: {day(due)}"
        + (f", {late} day{'' if late == 1 else 's'} late" if late > 0 else ""),
        f"Status: {booking.get_status_display()}",
        f"Contract: {booking.contract_id or 'none found'}",
        *(
            [f"Contract back: {booking.return_contract_id}"]
            if booking.return_contract_id
            else []
        ),
        f"Fee on delivery: {booking.fee:,} ISK",
        f"Booking {booking.pk}",
    ]


def _thread_name(booking: ShipBooking) -> str:
    slug = re.sub(
        r"[^a-z0-9]+", "-", booking.character.character_name.lower()
    ).strip("-")
    return f"ships-{slug}"[:100].strip("-")


def open_ticket(booking_id: int) -> None:
    booking = (
        ShipBooking.objects.select_related(
            "ticket",
            "pilot",
            "character",
            "run__character",
            "run__hauler",
            "run__origin",
            "run__destination",
        )
        .prefetch_related("items")
        .filter(pk=booking_id)
        .first()
    )
    if booking is None or booking.ticket_message_id:
        return
    pilot = DiscordUser.objects.filter(user=booking.pilot).first()
    category = help_category()
    channel_id = HelpTicketPanel.get_solo().channel_id
    if pilot is None or category is None or not channel_id:
        logger.error(
            "Ship booking %s has no Discord account, freight help topic or "
            "#help channel",
            booking.pk,
        )
        return
    lines = booking_lines(booking)
    if booking.ticket is None:
        name = _thread_name(booking)
        thread = discord.create_private_thread(channel_id, name)
        booking.ticket = HelpTicket.objects.create(
            category=category,
            opener_discord_id=pilot.id,
            opener=booking.pilot,
            thread_id=int(thread["id"]),
            thread_name=name,
            body="\n".join(lines),
        )
        ShipBooking.objects.filter(pk=booking.pk).update(ticket=booking.ticket)
    try:
        discord.add_thread_member(booking.ticket.thread_id, pilot.id)
    except requests.HTTPError:
        logger.warning(
            "Could not add the pilot to ticket thread %s",
            booking.ticket.thread_id,
            exc_info=True,
        )
    staff = category_discord_ids(category)
    hauler = DiscordUser.objects.filter(user=booking.run.hauler.user).first()
    people = [
        pilot.id,
        *([hauler.id] if hauler else []),
        *staff,
    ]
    ping = " ".join(f"<@{discord_id}>" for discord_id in people[1:])
    message = discord.create_message(
        booking.ticket.thread_id,
        payload={
            "content": (
                f"<@{pilot.id}> needs help with ships on the way. {ping}"
            ).strip(),
            "allowed_mentions": {
                "parse": [],
                "users": [str(i) for i in dict.fromkeys(people)][:100],
            },
            "embeds": [
                {
                    "color": FLEET_RED,
                    "author": {
                        "name": booking.character.character_name[:256],
                        "icon_url": (
                            "https://images.evetech.net/characters/"
                            f"{booking.character.character_id}"
                            "/portrait?size=64"
                        ),
                    },
                    "description": "\n".join(lines)[:4096],
                }
            ],
        },
    ).json()
    ShipBooking.objects.filter(pk=booking.pk).update(
        ticket_message_id=int(message["id"])
    )
