"""Discord side of pilots buying LP from us.

An order from outside the alliance opens a help ticket with everything in it;
the team's buttons there move the order on. Each step saves what it did before
the next, so a retry carries on instead of posting twice. An order from one of
our own pilots only tells the team, who work it on the LP desk. The buttons
are handled by the bot (bot/app/lp_purchases); their ids must match
bot/app/custom_ids.py.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta

import requests

from app.links import site_url
from discord.client import DiscordClient
from discord.models import DiscordUser
from discord.outbox import queue_channel_message
from help_tickets.helpers.panel import category_discord_ids
from help_tickets.models import HelpTicket, HelpTicketPanel
from industry.helpers.lp_buyback_discord import (
    conversion_team_mentions,
    conversion_team_role_ids,
    lp_conversion_alert_channel_id,
)
from industry.helpers.lp_purchases import help_category
from industry.models import IndustryLoyaltyPointPurchase

logger = logging.getLogger(__name__)
discord = DiscordClient()

Purchase = IndustryLoyaltyPointPurchase
Status = IndustryLoyaltyPointPurchase.Status

CUSTOM_ID_PREFIXES = {
    "take": "lp_purchase:take:",
    "cant_fill": "lp_purchase:cant_fill:",
    "isk_received": "lp_purchase:isk:",
    "sent": "lp_purchase:sent:",
    "refund": "lp_purchase:refund:",
}
FLEET_RED = 0xBA3920
BLUE, GREY = 1, 2
DESK_PATH = "/industry/loyalty/desk/"
# Leave the ticket tasks time to run, and retry, before the sweep steps in.
TICKET_GRACE = timedelta(minutes=10)


def custom_id(action: str, purchase_id: int) -> str:
    return f"{CUSTOM_ID_PREFIXES[action]}{int(purchase_id)}"


def _plain(text: str) -> str:
    """A name can't add Discord formatting to our message."""
    return re.sub(r"([\\*_~`|>\[\]()<@#])", r"\\\1", text)


def _mentions(discord_ids: list[int]) -> dict:
    return {"parse": [], "users": [str(i) for i in discord_ids][:100]}


def _goods(purchase: Purchase) -> str:
    """What the buyer gets, e.g. "810,000 LP" or "21 blueprints"."""
    if purchase.delivery == Purchase.Delivery.LP:
        return f"{purchase.quantity:,} LP"
    count = sum(item.quantity for item in purchase.items.all())
    return f"{count:,} blueprint{'' if count == 1 else 's'}"


def _buttons(purchase: Purchase, *actions: str) -> list[dict]:
    labels = {
        "take": "Take the order",
        "cant_fill": "Can't fill it",
        "isk_received": "ISK received",
        "sent": (
            "LP sent"
            if purchase.delivery == Purchase.Delivery.LP
            else "Blueprints sent"
        ),
        "refund": "ISK sent back",
    }
    return [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": (
                        GREY if action in ("cant_fill", "refund") else BLUE
                    ),
                    "label": labels[action],
                    "custom_id": custom_id(action, purchase.pk),
                }
                for action in actions
            ],
        }
    ]


def ticket_url(purchase: Purchase) -> str:
    """The thread in Discord, "" until the buyer is in it."""
    if not purchase.ticket or not purchase.ticket_message_id:
        return ""
    return (
        f"https://discord.com/channels/{discord.guild_id}/"
        f"{purchase.ticket.thread_id}"
    )


def order_lines(purchase: Purchase) -> list[str]:
    lines = [
        f"{item.quantity} × {item.type_name}: "
        f"{item.quantity * item.lp_cost:,} LP"
        for item in purchase.items.all()
    ]
    if lines:
        lines.append("")
    lines += [
        f"Buying: {_goods(purchase)}",
        f"Send to: {_plain(purchase.send_to_name)}",
    ]
    if purchase.delivery == Purchase.Delivery.BLUEPRINTS:
        lines += [
            f"LP: {purchase.quantity:,} at {purchase.isk_per_lp:,} ISK",
            f"LP store: {purchase.store_isk:,} ISK",
            f"{purchase.conversion_fee_percent}% conversion fee: "
            f"{purchase.fee_isk:,} ISK",
        ]
    lines.append(f"Pays: **{purchase.total_isk:,} ISK**")
    return lines


def tell_team(purchase: Purchase, event: str = "placed") -> None:
    """One post to the LP team: a pilot of ours is sending a contract, or
    changed their mind."""
    channel_id = lp_conversion_alert_channel_id()
    if not channel_id:
        logger.warning("No LP alert channel: %s not posted", purchase)
        return
    buyer = _plain(purchase.buyer_character_name)
    if event == Status.WITHDRAWN:
        text = (
            f"{buyer} withdrew {purchase.reference} ({_goods(purchase)}). "
            "Turn their contract down if there is one."
        )
    else:
        text = (
            f"{buyer} is buying {_goods(purchase)} for "
            f"{purchase.total_isk:,} ISK. Their contract says "
            f'"{purchase.reference}".'
        )
    queue_channel_message(
        channel_id,
        payload={
            "content": (
                f"{' '.join(conversion_team_mentions())} "
                f"{text}\n{site_url(DESK_PATH)}"
            ).strip(),
            "allowed_mentions": {
                "parse": [],
                "roles": conversion_team_role_ids(),
            },
        },
        context=f"lp_purchase {purchase.pk}",
    )


def opening_payload(purchase: Purchase, buyer_discord_id: int) -> dict:
    category = help_category()
    staff = category_discord_ids(category) if category else []
    ping = " ".join(f"<@{discord_id}>" for discord_id in staff)
    return {
        "content": (
            f"<@{buyer_discord_id}> wants to buy {_goods(purchase)}. {ping}"
        ).strip(),
        "allowed_mentions": _mentions([buyer_discord_id, *staff]),
        "embeds": [
            {
                "color": FLEET_RED,
                "author": {
                    "name": purchase.buyer_character_name[:256],
                    "icon_url": (
                        "https://images.evetech.net/characters/"
                        f"{purchase.buyer_character_id}/portrait?size=64"
                    ),
                },
                "description": "\n".join(
                    [
                        *filter(
                            None, [_plain(purchase.buyer_corporation_name)]
                        ),
                        "",
                        *order_lines(purchase),
                    ]
                )[:4096],
            }
        ],
        "components": _buttons(purchase, "take", "cant_fill"),
    }


def _thread_name(purchase: Purchase) -> str:
    slug = re.sub(
        r"[^a-z0-9]+", "-", purchase.buyer_character_name.lower()
    ).strip("-")
    return f"loyalty-points-{slug}"[:100].strip("-")


def _load(purchase_id: int) -> Purchase | None:
    return (
        Purchase.objects.select_related("ticket", "buyer", "handled_by")
        .prefetch_related("items")
        .filter(pk=purchase_id)
        .first()
    )


def open_ticket(purchase_id: int) -> None:
    purchase = _load(purchase_id)
    if purchase is None or not purchase.is_open or purchase.ticket_message_id:
        return
    was = purchase.status
    buyer = DiscordUser.objects.filter(user=purchase.buyer).first()
    category = help_category()
    channel_id = HelpTicketPanel.get_solo().channel_id
    if buyer is None or category is None or not channel_id:
        logger.error(
            "%s has no Discord account, loyalty points category or #help "
            "channel",
            purchase.reference,
        )
        return
    if purchase.ticket is None:
        name = _thread_name(purchase)
        thread = discord.create_private_thread(channel_id, name)
        purchase.ticket = HelpTicket.objects.create(
            category=category,
            opener_discord_id=buyer.id,
            opener=purchase.buyer,
            thread_id=int(thread["id"]),
            thread_name=name,
            body="\n".join(
                [f"Buy {_goods(purchase)}", *order_lines(purchase)]
            ),
        )
        Purchase.objects.filter(pk=purchase.pk).update(ticket=purchase.ticket)
    try:
        discord.add_thread_member(purchase.ticket.thread_id, buyer.id)
    except requests.HTTPError:
        # Not on our server (yet): the site shows them the same steps.
        logger.warning(
            "Could not add the buyer to ticket thread %s",
            purchase.ticket.thread_id,
            exc_info=True,
        )
    message = discord.create_message(
        purchase.ticket.thread_id, payload=opening_payload(purchase, buyer.id)
    ).json()
    Purchase.objects.filter(pk=purchase.pk).update(
        ticket_message_id=int(message["id"])
    )
    # Moved on while the ticket was being opened: update_ticket found nothing
    # to update then, so say it now.
    purchase.refresh_from_db(fields=["status"])
    if purchase.status != was:
        post_update(purchase_id, purchase.status)
        finish_ticket(purchase_id)


def _event_payload(purchase: Purchase, event: str) -> dict:
    buyer_id = purchase.ticket.opener_discord_id
    ping = f"<@{buyer_id}>"
    goods = _goods(purchase)
    components = []
    if event == Status.AWAITING_ISK:
        if purchase.contract_to:
            text = (
                f"{ping} We'll fill your order. Send the ISK in a private "
                f"contract:\nTo: **{_plain(purchase.contract_to)}**\n"
                f"I will pay: **{purchase.total_isk:,}**\n"
                f"Description: **{purchase.reference}**"
            )
        else:
            text = (
                f"{ping} We'll fill your order for "
                f"{purchase.total_isk:,} ISK. We'll tell you here who to "
                "send the contract to."
            )
        components = _buttons(purchase, "isk_received", "cant_fill")
    elif event == Status.ISK_RECEIVED:
        text = (
            f"{ping} We have your ISK. {goods} on the way to "
            f"{_plain(purchase.send_to_name)}."
        )
        components = _buttons(purchase, "sent", "refund")
    elif event == Status.COMPLETED:
        text = (
            f"{ping} {goods} sent to {_plain(purchase.send_to_name)}. "
            "Ticket closed."
        )
    elif event == Status.REFUNDED:
        text = (
            f"{ping} We can't fill this order. Your ISK is on its way back. "
            "Ticket closed."
        )
    elif event == Status.CANT_FILL:
        text = f"{ping} We can't fill this order. Ticket closed."
    else:
        text = "The order was withdrawn. Ticket closed."
    return {
        "content": text,
        "allowed_mentions": _mentions([buyer_id]),
        "components": components,
    }


def _with_open_ticket(purchase_id: int) -> Purchase | None:
    """The order, when its ticket is posted and still open."""
    purchase = _load(purchase_id)
    if (
        purchase is None
        or purchase.ticket_message_id is None
        or purchase.ticket is None
        or purchase.ticket.status != HelpTicket.STATUS_OPEN
    ):
        return None
    return purchase


def post_update(purchase_id: int, event: str) -> None:
    """Say in the ticket what just happened, with the team's next buttons."""
    purchase = _with_open_ticket(purchase_id)
    if purchase is not None:
        discord.create_message(
            purchase.ticket.thread_id, payload=_event_payload(purchase, event)
        )


def finish_ticket(purchase_id: int) -> None:
    """Close the ticket of an order that is over. Safe to run twice."""
    purchase = _with_open_ticket(purchase_id)
    if purchase is None or purchase.is_open:
        return
    # The buttons have nothing left to do.
    discord.update_message(
        purchase.ticket.thread_id,
        purchase.ticket_message_id,
        payload={"components": []},
    )
    _close(purchase)


def _close(purchase: Purchase) -> None:
    ticket = purchase.ticket
    discord.close_thread(ticket.thread_id)
    ticket.mark_closed(
        closed_by_discord_id=None,
        closed_by=purchase.handled_by,
        close_reason=purchase.get_status_display(),
    )


def sweep_tickets(now) -> dict:
    """Hourly: open the tickets that never opened, and close the ones whose
    order is over but that stayed open."""
    # pylint: disable=import-outside-toplevel
    from industry.tasks import open_lp_purchase_ticket_task

    before = now - TICKET_GRACE
    stats = {"tickets_opened": 0, "tickets_closed": 0}
    missing = Purchase.objects.filter(
        uses_ticket=True,
        ticket_message_id__isnull=True,
        status__in=Purchase.OPEN_STATUSES,
        created_at__lte=before,
    )
    for pk in missing.values_list("pk", flat=True):
        open_lp_purchase_ticket_task.delay(pk)
        stats["tickets_opened"] += 1
    over = (
        Purchase.objects.filter(
            ticket__status=HelpTicket.STATUS_OPEN,
            status_changed_at__lte=before,
        )
        .exclude(status__in=Purchase.OPEN_STATUSES)
        .select_related("ticket", "handled_by")
    )
    for purchase in over:
        try:
            if purchase.ticket_message_id:
                finish_ticket(purchase.pk)
            else:
                # Its thread was made, then Discord stopped answering.
                _close(purchase)
            stats["tickets_closed"] += 1
        except requests.RequestException:
            logger.warning(
                "Could not close the ticket of %s",
                purchase.reference,
                exc_info=True,
            )
    return stats
