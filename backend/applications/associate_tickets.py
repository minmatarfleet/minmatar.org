"""The help ticket of a corporation joining Associates.

Runs in Celery only. Each step saves what it did before the next, so a retry
carries on instead of posting twice. The buttons are handled by the bot
(bot/app/associates); their ids must match bot/app/custom_ids.py.
"""

from __future__ import annotations

import logging
import re

import requests

from app.links import site_url
from applications.associates import JOIN_DELAY, help_category
from applications.models import AssociateRequest
from discord.client import DiscordClient
from discord.models import DiscordUser
from help_tickets.helpers.panel import category_discord_ids
from help_tickets.models import HelpTicket, HelpTicketPanel

logger = logging.getLogger(__name__)
discord = DiscordClient()

ACCEPT_CUSTOM_ID_PREFIX = "associate:accept:"
MISSING_CUSTOM_ID_PREFIX = "associate:missing:"

FLEET_RED = 0xBA3920
PAGE_PATH = "/alliance/corporations/associates/bring/"

FIX_TEXT = {
    AssociateRequest.FIX_NO_APPLICATION: (
        "we can't see an application from {name} in EVE."
    ),
    AssociateRequest.FIX_TRANSFERS_ON: (
        "{name} still accepts structure transfers in EVE."
    ),
}


def accept_custom_id(request_id: int) -> str:
    return f"{ACCEPT_CUSTOM_ID_PREFIX}{int(request_id)}"


def missing_custom_id(request_id: int) -> str:
    return f"{MISSING_CUSTOM_ID_PREFIX}{int(request_id)}"


def page_url(request: AssociateRequest) -> str:
    return site_url(f"{PAGE_PATH}?corporation={request.corporation_id}")


def ticket_url(request: AssociateRequest) -> str:
    """The thread in Discord, "" until the CEO is in it."""
    if not request.ticket or not request.ticket_message_id:
        return ""
    return (
        f"https://discord.com/channels/{discord.guild_id}/"
        f"{request.ticket.thread_id}"
    )


def check_lines(request: AssociateRequest) -> list[str]:
    return [
        "CEO signed in",
        (
            "No structures"
            if request.structures_checked
            else "No structures, says the CEO"
        ),
        "Not in an alliance",
        "Transfers off and applied, says the CEO",
    ]


def _buttons(request: AssociateRequest) -> list[dict]:
    return [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 1,
                    "label": "Accepted in EVE",
                    "custom_id": accept_custom_id(request.pk),
                },
                {
                    "type": 2,
                    "style": 2,
                    "label": "Something's missing",
                    "custom_id": missing_custom_id(request.pk),
                },
            ],
        }
    ]


def _plain(text: str) -> str:
    """A corporation's name can't add Discord formatting to our message."""
    return re.sub(r"([\\*_~`|>\[\]()<@#])", r"\\\1", text)


def _mentions(discord_ids: list[int]) -> dict:
    return {"parse": [], "users": [str(i) for i in discord_ids][:100]}


def _staff_discord_ids() -> list[int]:
    category = help_category()
    return category_discord_ids(category) if category else []


def _ping(discord_ids: list[int]) -> str:
    return " ".join(f"<@{discord_id}>" for discord_id in discord_ids)


def opening_payload(request: AssociateRequest, ceo_discord_id: int) -> dict:
    staff = _staff_discord_ids()
    members = request.member_count
    return {
        "content": (
            f"<@{ceo_discord_id}> wants to bring "
            f"{_plain(request.corporation_name)} into Associates. "
            f"{_ping(staff)}"
        ).strip(),
        "allowed_mentions": _mentions([ceo_discord_id, *staff]),
        "embeds": [
            {
                "color": FLEET_RED,
                "author": {
                    "name": request.corporation_name[:256],
                    "icon_url": (
                        "https://images.evetech.net/corporations/"
                        f"{request.corporation_id}/logo?size=64"
                    ),
                },
                "description": "\n".join(
                    [
                        f"CEO {_plain(request.ceo_name)}, {members} "
                        f"member{'' if members == 1 else 's'}",
                        "",
                        *(f"✓ {line}" for line in check_lines(request)),
                    ]
                ),
            }
        ],
        "components": _buttons(request),
    }


def _thread_name(request: AssociateRequest) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", request.ceo_name.lower()).strip("-")
    return f"build-{slug}"[:100].strip("-")


def open_ticket(request_id: int) -> None:
    request = (
        AssociateRequest.objects.select_related("ticket", "user")
        .filter(pk=request_id)
        .first()
    )
    if request is None or not request.is_open or request.ticket_message_id:
        return
    was = request.status
    ceo = DiscordUser.objects.filter(user=request.user).first()
    category = help_category()
    channel_id = HelpTicketPanel.get_solo().channel_id
    if ceo is None or category is None or not channel_id:
        logger.error(
            "Associate request %s has no Discord account, BUILD category or "
            "#help channel",
            request_id,
        )
        return
    if request.ticket is None:
        name = _thread_name(request)
        thread = discord.create_private_thread(channel_id, name)
        request.ticket = HelpTicket.objects.create(
            category=category,
            opener_discord_id=ceo.id,
            opener=request.user,
            thread_id=int(thread["id"]),
            thread_name=name,
            body="\n".join(
                [
                    f"Bring {request.corporation_name} into Associates",
                    *check_lines(request),
                ]
            ),
        )
        AssociateRequest.objects.filter(pk=request.pk).update(
            ticket=request.ticket
        )
    try:
        discord.add_thread_member(request.ticket.thread_id, ceo.id)
    except requests.HTTPError:
        # Not on our server (yet): the site shows them the same steps.
        logger.warning(
            "Could not add the CEO to ticket thread %s",
            request.ticket.thread_id,
            exc_info=True,
        )
    message = discord.create_message(
        request.ticket.thread_id, payload=opening_payload(request, ceo.id)
    ).json()
    AssociateRequest.objects.filter(pk=request.pk).update(
        ticket_message_id=int(message["id"])
    )
    # Decided while the ticket was being opened: update_ticket found nothing
    # to update then, so say it now.
    request.refresh_from_db(fields=["status"])
    if request.status != was:
        post_update(request_id, request.status)
        finish_ticket(request_id)


def _event_payload(request: AssociateRequest, event: str, ceo_id: int) -> dict:
    name = _plain(request.corporation_name)
    if event == "accepted":
        joins = int((request.status_since + JOIN_DELAY).timestamp())
        text = f"<@{ceo_id}> {name} is accepted. You join <t:{joins}:F>."
        return {"content": text, "allowed_mentions": _mentions([ceo_id])}
    if event == "joined":
        return {
            "content": f"<@{ceo_id}> {name} is in Associates. Welcome!",
            "allowed_mentions": _mentions([ceo_id]),
        }
    if event == "fixing":
        what = FIX_TEXT.get(request.fix_reason)
        text = what.format(name=name) if what else _plain(request.fix_note)
        return {
            "content": (
                f"<@{ceo_id}> One thing to fix: {text}\n{page_url(request)}"
            ),
            "allowed_mentions": _mentions([ceo_id]),
        }
    if event == "fixed":
        staff = _staff_discord_ids()
        return {
            "content": f"{_ping(staff)} {name} says it's fixed.".strip(),
            "allowed_mentions": _mentions(staff),
            "components": _buttons(request),
        }
    return {
        "content": f"{name} isn't joining for now. Ticket closed.",
        "allowed_mentions": _mentions([]),
    }


def _open_ticket_of(request_id: int) -> AssociateRequest | None:
    """The request, when its ticket is posted and still open."""
    return (
        AssociateRequest.objects.select_related("ticket", "decided_by")
        .filter(
            pk=request_id,
            ticket__status=HelpTicket.STATUS_OPEN,
            ticket_message_id__isnull=False,
        )
        .first()
    )


def post_update(request_id: int, event: str) -> None:
    """Say in the ticket what just happened."""
    request = _open_ticket_of(request_id)
    if request is not None:
        discord.create_message(
            request.ticket.thread_id,
            payload=_event_payload(
                request, event, request.ticket.opener_discord_id
            ),
        )


def finish_ticket(request_id: int) -> None:
    """Close the ticket of a request that is over. Safe to run twice."""
    request = _open_ticket_of(request_id)
    if request is None or request.is_open:
        return
    ticket = request.ticket
    # The buttons have nothing left to do.
    discord.update_message(
        ticket.thread_id,
        request.ticket_message_id,
        payload={"components": []},
    )
    discord.close_thread(ticket.thread_id)
    ticket.mark_closed(
        closed_by_discord_id=None,
        closed_by=request.decided_by,
        close_reason=request.get_status_display(),
    )
