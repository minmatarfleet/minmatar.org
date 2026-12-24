"""A pilot's own help ticket in #help (#3850, step 6).

The bot opens a ticket from the panel in #help; this opens the same one: a
private thread with the pilot, the team's mention, the details and the
bot's own Close buttons (bot/app/tickets/ticket_flow.py). Discord answers
in the call, with one attempt, because the ticket is only kept if its
thread exists.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta

from django.utils import timezone

from discord.models import DiscordUser
from help_tickets.helpers.panel import category_discord_ids
from help_tickets.models import (
    HelpRequestCategory,
    HelpTicket,
    HelpTicketPanel,
)

from . import discord_api
from .arguments import choice_of, misfit, need, text, whole_id
from .discord_api import AgentDiscordError
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import NOT_FOUND, SiteRefused

logger = logging.getLogger(__name__)

# The bot allows one new ticket a minute (TICKET_COOLDOWN_SECONDS).
COOLDOWN = timedelta(seconds=60)
# As long as the bot's own form allows. Discord takes 6,000 characters over
# one message's embeds, and 2,000 beside them.
MAX_BODY = 2000
MAX_WELCOME = 3500
GREEN = 0x2ECC71
PRIVATE_THREAD = 12
WEEK_IN_MINUTES = 10080
MAX_MENTIONS = 80

CLOSE_CUSTOM_ID_PREFIX = "help_ticket_close:"
CLOSE_REASON_CUSTOM_ID_PREFIX = "help_ticket_close_reason:"


def close_custom_id(ticket_id: int) -> str:
    return f"{CLOSE_CUSTOM_ID_PREFIX}{ticket_id}"


def close_reason_custom_id(ticket_id: int) -> str:
    return f"{CLOSE_REASON_CUSTOM_ID_PREFIX}{ticket_id}"


def _buttons(ticket_id: int) -> list[dict]:
    """The bot's Close buttons; it answers them."""
    return [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 4,
                    "label": label,
                    "emoji": {"name": "🔒"},
                    "custom_id": custom_id,
                }
                for label, custom_id in (
                    ("Close", close_custom_id(ticket_id)),
                    ("Close With Reason", close_reason_custom_id(ticket_id)),
                )
            ],
        }
    ]


def _thread_name(code: str, username: str) -> str:
    """The bot's own name for a ticket (sanitize_thread_name)."""
    name = re.sub(r"[^a-z0-9]+", "-", f"{code}-{username}".lower())
    return name.strip("-")[:100] or "help-ticket"


def _discord(function, *args):
    try:
        return function(*args)
    except AgentDiscordError as e:
        raise SiteRefused(f"Discord: {e}") from e


def _message(category, ticket: HelpTicket, username: str) -> dict:
    team = category_discord_ids(category)[:MAX_MENTIONS]
    if not team:
        logger.warning("Nobody to mention for help topic %s", category.code)
    welcome = category.description or (
        f"Thanks for reaching out to {category.title}. Someone from the team "
        "will get back to you when they can."
    )
    return {
        "content": " ".join(f"<@{discord_id}>" for discord_id in team),
        "allowed_mentions": {
            "parse": [],
            "users": [str(discord_id) for discord_id in team],
        },
        "embeds": [
            {
                "title": category.title,
                "description": welcome[:MAX_WELCOME],
                "color": GREEN,
            },
            {
                "title": "Details",
                "description": ticket.body,
                "color": GREEN,
                "footer": {"text": f"Written by {username}'s assistant"[:200]},
            },
        ],
        "components": _buttons(ticket.pk),
    }


def _open(user, category: HelpRequestCategory, body: str) -> None:
    pilot = _discord_account(user)
    channel_id = HelpTicketPanel.get_solo().channel_id
    if not channel_id:
        raise SiteRefused("The site doesn't know the #help channel.")
    name = _thread_name(category.code, user.username)
    thread = _discord(
        discord_api.create_thread,
        str(channel_id),
        {
            "name": name,
            "type": PRIVATE_THREAD,
            "invitable": False,
            "auto_archive_duration": WEEK_IN_MINUTES,
        },
    )
    ticket = HelpTicket.objects.create(
        category=category,
        opener_discord_id=pilot.id,
        opener=user,
        thread_id=int(thread["id"]),
        thread_name=name,
        body=body,
    )
    try:
        discord_api.add_thread_member(thread["id"], str(pilot.id))
        discord_api.post_message(
            thread["id"], _message(category, ticket, user.username)
        )
    except AgentDiscordError as e:
        if e.status is None or e.status >= 500:
            # Discord may have done it: the team may have been pinged, so the
            # ticket and its thread stay, and a retry waits its minute.
            raise SiteRefused(
                f"Discord didn't answer clearly ({e}). Ticket {ticket.pk} "
                "is open: have the pilot look for its thread on Discord "
                "before asking again."
            ) from e
        # A ticket nobody was told about is no ticket.
        ticket.delete()
        try:
            discord_api.close_thread(thread["id"])
        except AgentDiscordError:
            logger.warning("Empty ticket thread %s stays open", thread["id"])
        raise SiteRefused(f"Discord: {e}") from e


def _discord_account(user) -> DiscordUser:
    pilot = DiscordUser.objects.filter(user=user).first()
    if pilot is None:
        raise SiteRefused("This pilot's Discord isn't linked to the site.")
    return pilot


def _open_tickets(user):
    return HelpTicket.objects.filter(
        opener=user, status=HelpTicket.STATUS_OPEN
    )


def _plan_open(user, args: dict) -> Plan:
    topics = {
        str(row.pk): (row.title, row)
        for row in HelpRequestCategory.objects.filter(is_active=True)
    }
    category = one_match("topic", need(args, "topic", "open"), topics)
    body = need(args, "details", "open").strip()
    _discord_account(user)
    if HelpTicket.objects.filter(
        opener=user, opened_at__gt=timezone.now() - COOLDOWN
    ).exists():
        raise SiteRefused(
            "This pilot opened a ticket a moment ago. Wait a minute."
        )

    def count() -> int:
        return _open_tickets(user).filter(category=category).count()

    open_now = count()
    return Plan(
        target=f"Help tickets about {category.title}",
        before=f"{open_now} open",
        after=f"{open_now + 1} open",
        save=lambda: _open(user, category, body),
        now=lambda: f"{count()} open",
        about={
            "details": body,
            "tells": "The team for this topic is pinged in a private "
            "Discord thread with the pilot.",
        },
        text=body,
    )


def _plan_close(user, args: dict) -> Plan:
    if "ticket_id" not in args:
        mine = ", ".join(
            f"{t.pk} ({t.category.title}, {t.opened_at:%d %b})"
            for t in _open_tickets(user).select_related("category")[:10]
        )
        raise misfit(
            f"close needs ticket_id. This pilot's open tickets: "
            f"{mine or 'none'}."
        )
    ticket = (
        HelpTicket.objects.filter(opener=user, pk=args["ticket_id"])
        .select_related("category")
        .first()
    )
    if ticket is None:
        raise SiteRefused(NOT_FOUND)
    why = args.get("details", "").strip()

    def now() -> str:
        return HelpTicket.objects.get(pk=ticket.pk).get_status_display()

    def save() -> None:
        # Posting in an archived thread opens it again, so the note is first.
        _discord(
            discord_api.post_message,
            str(ticket.thread_id),
            {
                "content": "🔒 Ticket closed by the pilot who opened it. "
                f"**Reason:** {why or 'No reason specified'}"[:2000],
                "allowed_mentions": {"parse": []},
            },
        )
        try:
            discord_api.close_thread(str(ticket.thread_id))
        except AgentDiscordError:
            # The note is posted, so the ticket is closed all the same.
            logger.warning("Closed ticket %s: thread stays open", ticket.pk)
        ticket.mark_closed(
            closed_by_discord_id=ticket.opener_discord_id,
            closed_by=user,
            close_reason=why,
        )

    return Plan(
        target=f"Help ticket {ticket.pk}, {ticket.category.title}",
        before=now(),
        after=dict(HelpTicket.STATUS_CHOICES)[HelpTicket.STATUS_CLOSED],
        save=save,
        now=now,
        text=why,
    )


TICKET_ACTIONS = {
    "open": Action(
        (
            "Does search_site already answer this?",
            "Has the pilot read the details, and do they want it sent?",
        ),
        RIGHT_AWAY,
    ),
    "close": Action(
        ("Did the pilot say the ticket is done with?",), RIGHT_AWAY
    ),
}


def _plan_ticket(user, args: dict) -> Plan:
    plan = _plan_open if args["action"] == "open" else _plan_close
    return plan(user, args)


HELP_TICKET_TOOLS = (
    ChangeTool(
        "open_help_ticket",
        AgentArea.TASKS,
        "Open a help ticket for the pilot: a private Discord thread with the "
        "team that handles it. Or close one the pilot opened.",
        {
            "action": choice_of("What to do.", TICKET_ACTIONS),
            "topic": text(
                "For open: the topic. Leave it wrong and the answer lists "
                "them all."
            ),
            "details": text(
                "For open: what the pilot needs, in their words, with links. "
                "For close: why, if they said.",
                MAX_BODY,
            ),
            "ticket_id": whole_id(
                "For close: the ticket. Left out, the answer lists the "
                "pilot's open tickets."
            ),
        },
        ("action",),
        "action",
        TICKET_ACTIONS,
        _plan_ticket,
        ("topic", "ticket_id"),
    ),
)
