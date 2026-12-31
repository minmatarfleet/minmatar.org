"""Orders an assistant fills in and the pilot places on the site (#3850,
step 5): from buyback's stock, LP, a message to a refiner, and industry
orders.

Each is a one-off change the pilot approves (one_offs.py): confirming the
preview files a request, and only Approve on the site places the order. The
plan checks what the website's endpoint would refuse, so the pilot hears it
before they are asked. The price is part of what they approve: when it moves,
the request can't be approved and the assistant asks again.
"""

from __future__ import annotations

from collections import Counter
from datetime import date

from buyback.endpoints.purchase.post_orders import post_orders as order_stock
from buyback.endpoints.schemas import (
    MAX_PASTE_CHARS,
    BuybackPurchaseFillRequest,
)
from buyback.helpers.purchase_fill import PurchaseFill
from buyback.helpers.purchase_orders import (
    PurchaseOrderError,
    price_purchase,
)
from buyback.models import BuybackPurchaseOrder
from campaigns.models import Campaign, CampaignStatus
from eveonline.helpers.characters import user_characters
from groups.helpers.feature_access import can_use_feature, community_denied
from industry.endpoints.loyalty.post_orders import post_orders as sell_lp
from industry.endpoints.loyalty.post_purchases import post_purchases
from industry.endpoints.loyalty.schemas import (
    CreateLoyaltyMarketOrderRequest,
    CreateLoyaltyPurchaseRequest,
)
from industry.endpoints.orders.delete_order import delete_order
from industry.endpoints.orders.patch_order import (
    PatchOrderRequest,
    patch_order,
)
from industry.endpoints.orders.post_order import (
    post_order,
    resolve_create_context,
)
from industry.endpoints.orders.post_order_cancel import (
    CancelOrderRequest,
    post_order_cancel,
)
from industry.endpoints.orders.schemas import CreateOrderRequest
from industry.endpoints.planner.post_ask_refiner import post_ask_refiner
from industry.endpoints.planner.schemas import AskRefinerRequestSchema
from industry.helpers.lp_market_orders import (
    EXPRESS,
    STANDARD,
    LpMarketOrderError,
    check_active_sell_limit,
    check_sell_quantity,
    pilot_sell_price,
)
from industry.helpers.lp_purchases import (
    Delivery,
    LpPurchaseError,
    destinations,
    price_order,
)
from industry.helpers.order_manage import is_order_manager
from industry.helpers.order_submit import (
    delivery_locations,
    user_owned_delivery_entity_names,
)
from industry.helpers.refiners import helper_refiners
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryOrder,
    IndustryOrderItemAssignment,
)
from manage_hub.assistant_requests import THE_PILOT
from notifications.types.industry import REFINING_ASKED
from notifications.service import effective_preferences

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .industry_work_tools import (
    COUNT,
    MOST_SHOWN,
    amounts,
    number,
    read_paste,
)
from .models import AgentArea
from .rules import Action, ChangeTool, Plan, one_match
from .site_calls import SiteRefused


def by_the_pilot(*questions: str) -> Action:
    return Action(questions, approver=THE_PILOT)


def _my_character(user, args: dict):
    """The character they named, or None when they named none."""
    if not args.get("character"):
        return None
    return one_match(
        "character",
        args["character"],
        {
            str(row.character_id): (row.character_name, row)
            for row in user_characters(user)
        },
    )


def _my_corporation(user, args: dict) -> tuple[int, str] | None:
    """The corporation whose LP they sell, or None when they named none."""
    if not args.get("corporation"):
        return None
    corporations, _ = destinations(user)
    return one_match(
        "corporation",
        args["corporation"],
        {str(pk): (name, (pk, name)) for pk, name in corporations},
    )


# From buyback's stock ------------------------------------------------------

STOCK_ACTIONS = {
    "order": by_the_pilot(
        "Did the pilot ask for these items and amounts?",
        "Did the pilot see the total they pay?",
    )
}


def _purchases(user) -> str:
    waiting = BuybackPurchaseOrder.objects.filter(
        created_by=user, status=BuybackPurchaseOrder.Status.PENDING
    ).count()
    return f"{waiting} purchases waiting for a contract"


def _purchase_text(fill: PurchaseFill) -> str:
    rows = [
        f"{pick.quantity:,} × {pick.name} at {pick.unit_price:,.2f} ISK"
        for pick in fill.picks
    ]
    left_out = [
        f"{row.quantity:,} × {row.name}" for row in fill.shortfalls
    ] + fill.unresolved_names
    if left_out:
        rows.append("Not in stock, left out: " + ", ".join(left_out))
    rows.append(f"You pay {fill.contract_total:,} ISK by contract")
    return "\n".join(rows)


def _plan_stock(user, args: dict) -> Plan:
    if community_denied(user):
        raise SiteRefused("Only members buy from buyback.")
    character = _my_character(user, args)
    payload = BuybackPurchaseFillRequest(
        paste=need(args, "paste", "order"),
        character_id=character and character.character_id,
    )
    try:
        fill = price_purchase(user, payload.paste.strip(), character=character)
    except (ValueError, PurchaseOrderError) as error:
        raise SiteRefused(str(error)) from error
    return Plan(
        target="A purchase from buyback's stock",
        before=_purchases(user),
        after=_purchase_text(fill),
        save=lambda: site_calls.call(user, order_stock, payload=payload),
        now=lambda: _purchases(user),
    )


# LP ------------------------------------------------------------------------

DELIVERIES = {
    "lp": Delivery.LP.value,
    "blueprints": Delivery.BLUEPRINTS.value,
}
TIERS = (STANDARD, EXPRESS)
LP_ACTIONS = {
    "buy": by_the_pilot(
        "Did the pilot ask for this much LP, or these ships?",
        "Did the pilot see the total they pay?",
        "Is send_to the corporation or character the pilot named?",
    ),
    "sell": by_the_pilot(
        "Did the pilot ask to sell this much LP?",
        "Did the pilot see what we pay for it?",
        "Does the pilot have this much of this LP?",
    ),
}


def _plan_sell(user, args: dict) -> Plan:
    if not can_use_feature(user, "industry.loyalty.trade"):
        raise SiteRefused("The site doesn't let you sell LP.")
    currency = IndustryLoyaltyPoint.objects.filter(
        pk=args["loyalty_point_id"], is_active=True
    ).first()
    if currency is None:
        raise misfit("There is no LP with that loyalty_point_id.")
    quantity = number(args, "quantity", "sell")
    tier = args.get("speed") or STANDARD
    character = _my_character(user, args)
    corporation = _my_corporation(user, args)
    if character and corporation:
        raise misfit("Name the character or the corporation, not both.")
    try:
        price = pilot_sell_price(currency, tier)
        check_sell_quantity(currency, quantity)
        check_active_sell_limit(user)
    except LpMarketOrderError as error:
        raise SiteRefused(str(error)) from error
    payload = CreateLoyaltyMarketOrderRequest(
        loyalty_point_id=currency.pk,
        side="sell",
        quantity=quantity,
        tier=tier,
        seller_character_id=character and character.character_id,
        seller_corporation_id=corporation and corporation[0],
        expected_isk_per_lp=price,
    )
    who = f" from {character.character_name}" if character else ""
    if corporation:
        who = f" from {corporation[1]}'s LP wallet"
    return Plan(
        target="Your LP sell order",
        before="no sell order in progress",
        after=(
            f"Sell {quantity:,} {currency.name} LP{who}, {tier}, at "
            f"{price:,} ISK each. We pay you {quantity * price:,} ISK"
        ),
        save=lambda: site_calls.call(user, sell_lp, payload=payload),
        now=lambda: "a sell order in progress",
    )


def _ships(args: dict) -> dict[int, int]:
    if not args.get("ships"):
        return {}
    lines, unknown = read_paste({"paste": args["ships"]}, "buy")
    if unknown:
        raise misfit(f"No item is called “{unknown[0][:80]}”.")
    ships: Counter[int] = Counter()
    for row in lines:
        ships[row["type_id"]] += row["quantity"]
    return dict(ships)


def _bought(order, delivery: str) -> str:
    price = order.price
    ships = amounts(
        [{"name": ship.name, "quantity": count} for ship, count in order.ships]
    )
    what = f"{price.quantity:,} {order.currency.name} LP"
    if delivery == Delivery.BLUEPRINTS:
        what = f"Blueprints for {ships} ({what})"
    elif order.ships:
        what = f"{what}, for {ships}"
    rows = [
        f"{what}, sent to {order.send_to_name}",
        f"{order.isk_per_lp:,} ISK each LP",
    ]
    if price.store_isk:
        rows.append(f"{price.store_isk:,} ISK for the LP store")
    if price.fee_percent:
        rows.append(f"{price.fee_percent}% fee on the LP")
    rows.append(f"You pay {price.total_isk:,} ISK in all")
    if order.ticket:
        rows.append("It opens a help ticket on Discord first")
    return "\n".join(rows)


def _plan_buy(user, args: dict) -> Plan:
    delivery = DELIVERIES[need(args, "delivery", "buy")]
    corporations, characters = destinations(user)
    send_to = one_match(
        "place to send it",
        need(args, "send_to", "buy"),
        {
            str(pk): (name, pk)
            for pk, name in (
                corporations if delivery == Delivery.LP else characters
            )
        },
    )
    ships = _ships(args)
    wanted = {
        "delivery": delivery,
        "quantity": args.get("quantity") or 0,
        "send_to_id": send_to,
    }
    try:
        order = price_order(
            user, args["loyalty_point_id"], items=ships, **wanted
        )
    except LpPurchaseError as error:
        raise SiteRefused(str(error)) from error
    payload = CreateLoyaltyPurchaseRequest(
        loyalty_point_id=order.currency.pk,
        items=[
            {"type_id": type_id, "quantity": quantity}
            for type_id, quantity in ships.items()
        ],
        total_isk=order.price.total_isk,
        **wanted,
    )
    return Plan(
        target="Your LP order",
        before="no LP order in progress",
        after=_bought(order, delivery),
        save=lambda: site_calls.call(user, post_purchases, payload=payload),
        now=lambda: "an LP order in progress",
    )


def _plan_lp(user, args: dict) -> Plan:
    return (_plan_buy if args["side"] == "buy" else _plan_sell)(user, args)


# A refiner -----------------------------------------------------------------

REFINER_ACTIONS = {
    "send": by_the_pilot(
        "Did the pilot agree to every word of the message?",
        "Did the pilot pick this refiner?",
    )
}


def _plan_ask(user, args: dict) -> Plan:
    if community_denied(user):
        raise SiteRefused("Only members ask someone to refine.")
    message = need(args, "message", "send").strip()
    refiner = one_match(
        "refiner",
        need(args, "refiner", "send"),
        {
            str(row.character.character_id): (
                row.character.character_name,
                row.character,
            )
            for row in helper_refiners(user)
        },
    )
    name = refiner.character_name
    if not any(
        effective_preferences(refiner.user)[REFINING_ASKED.key].values()
    ):
        raise SiteRefused(
            f"{name} doesn't take these messages. Ask someone else."
        )
    return Plan(
        target=f"A Discord message to {name}, who refines for others",
        before="not sent",
        after=message,
        save=lambda: site_calls.call(
            user,
            post_ask_refiner,
            character_id=refiner.character_id,
            payload=AskRefinerRequestSchema(message=message),
        ),
        now=lambda: "sent",
        text=message,
    )


# Industry orders -----------------------------------------------------------

NO_CAMPAIGN = "no campaign"
PRICES = {
    "jita_buy": "the Jita buy price",
    "jita_split": "halfway between Jita buy and sell",
    "jita_sell": "the Jita sell price",
}
PLACE_ACTIONS = {
    "place": by_the_pilot(
        "Did the pilot ask for these items and amounts?",
        "Did the pilot say when they need it, and where?",
        "Is contract_to the pilot or corporation that pays for it?",
    ),
    "set_campaign": by_the_pilot("Did the pilot name this campaign?"),
    "clear_campaign": by_the_pilot(
        "Did the pilot say to take the order off its campaign?"
    ),
}
CANCEL_ACTIONS = {
    "cancel": by_the_pilot(
        "Did the pilot ask to cancel this order, and no other?",
        "Does the pilot know who already works on it?",
    )
}


def _campaign(args: dict, verb: str) -> Campaign:
    """One an order can support. An undisclosed one is never named to an
    assistant, whoever asks."""
    return one_match(
        "campaign",
        need(args, "campaign", verb),
        {
            row.slug: (row.name, row)
            for row in Campaign.objects.filter(
                status__in=(CampaignStatus.SCHEDULED, CampaignStatus.ACTIVE),
                undisclosed=False,
            )
        },
    )


def _needed_by(args: dict) -> date:
    try:
        return date.fromisoformat(need(args, "needed_by", "place").strip())
    except ValueError as error:
        raise misfit("needed_by is a date, like 2027-01-31.") from error


def _checked(user, payload: CreateOrderRequest) -> dict:
    """The order as the website reads it, or its refusal."""
    context, refusal = resolve_create_context(
        site_calls.site_request(user, "POST"), payload
    )
    if refusal is None:
        return context
    body = refusal[1]
    detail = body["detail"] if isinstance(body, dict) else body.detail
    raise SiteRefused(str(detail))


def _open_orders(user) -> str:
    many = IndustryOrder.objects.filter(
        created_by=user, fulfilled_at__isnull=True
    ).count()
    return f"{many} open orders placed by you"


def _plan_place(user, args: dict) -> Plan:
    items, unknown = read_paste(args, "place")
    if unknown:
        raise misfit(f"No item is called “{unknown[0][:80]}”.")
    location = one_match(
        "delivery location",
        need(args, "location", "place"),
        {
            str(row.pk): (row.short_name or row.location_name, row)
            for row in delivery_locations(user).exclude(
                deployment_campaign__undisclosed=True
            )
        },
    )
    contract_to = one_match(
        "name to contract it to",
        need(args, "contract_to", "place"),
        {
            name: (name, name)
            for name in sorted(user_owned_delivery_entity_names(user))
        },
    )
    campaign = _campaign(args, "place") if args.get("campaign") else None
    character = _my_character(user, args)
    price = args.get("price") or "jita_split"
    payload = CreateOrderRequest(
        needed_by=_needed_by(args),
        character_id=character and character.character_id,
        location_id=location.pk,
        contract_to=contract_to,
        campaign_id=campaign and campaign.pk,
        items=[
            {
                "eve_type_id": row["type_id"],
                "quantity": row["quantity"],
                "price_basis": price,
            }
            for row in items
        ],
    )
    order = _checked(user, payload)
    return Plan(
        target="A new industry order",
        before=_open_orders(user),
        after="\n".join(
            (
                *(f"{row['quantity']:,} × {row['name']}" for row in items),
                f"Needed by {payload.needed_by.isoformat()} at "
                f"{location.short_name or location.location_name}",
                f"Ordered by {order['character'].character_name}, "
                f"contracted to {contract_to}",
                f"Each at {PRICES[price]} on the day it is placed, and "
                "never under what it costs to build",
                f"For {campaign.name}" if campaign else NO_CAMPAIGN.title(),
            )
        ),
        save=lambda: site_calls.call(user, post_order, payload=payload),
        now=lambda: _open_orders(user),
    )


def _order(args: dict, verb: str) -> IndustryOrder:
    order = (
        IndustryOrder.objects.filter(pk=number(args, "order_id", verb))
        .select_related("character", "campaign")
        .first()
    )
    if order is None:
        raise misfit("There is no industry order with that order_id.")
    return order


def _owns(user, order: IndustryOrder) -> bool:
    return bool(order.character and order.character.user_id == user.pk)


def _plan_campaign(user, args: dict) -> Plan:
    verb = args["action"]
    order = _order(args, verb)
    if not (_owns(user, order) or is_order_manager(user)):
        raise SiteRefused(
            "You may only update orders for your own characters."
        )
    if order.campaign and order.campaign.undisclosed:
        raise SiteRefused("Change this order's campaign on the site.")
    campaign = _campaign(args, verb) if verb == "set_campaign" else None

    def seen() -> str:
        now = IndustryOrder.objects.select_related("campaign").get(pk=order.pk)
        return now.campaign.name if now.campaign else NO_CAMPAIGN

    return Plan(
        target=f"The campaign of industry order {order.pk}",
        before=seen(),
        after=campaign.name if campaign else NO_CAMPAIGN,
        save=lambda: site_calls.call(
            user,
            patch_order,
            order_id=order.pk,
            payload=PatchOrderRequest(campaign_id=campaign and campaign.pk),
        ),
        now=seen,
    )


def _plan_place_or_attach(user, args: dict) -> Plan:
    plan = _plan_place if args["action"] == "place" else _plan_campaign
    return plan(user, args)


def _order_text(order: IndustryOrder) -> str:
    rows = [
        {"name": row.eve_type.name, "quantity": row.quantity}
        for row in order.items.select_related("eve_type").order_by("pk")
    ]
    items = amounts(rows[:MOST_SHOWN])
    if len(rows) > MOST_SHOWN:
        items += f" and {len(rows) - MOST_SHOWN} more items"
    working = (
        IndustryOrderItemAssignment.objects.filter(order_item__order=order)
        .values("character_id")
        .distinct()
        .count()
    )
    owner = order.character.character_name if order.character else "nobody"
    return (
        f"{items}, for {owner}, needed by {order.needed_by.isoformat()}. "
        f"{working} characters took work on it"
    )


def _plan_cancel(user, args: dict) -> Plan:
    order = _order(args, "cancel")
    message = (args.get("message") or "").strip()
    if _owns(user, order):
        if message:
            raise misfit("Your own order goes without a message.")
        after = "Cancelled for good. Nobody gets a message about it"

        def save():
            return site_calls.call(user, delete_order, order_id=order.pk)

    elif is_order_manager(user):
        if not 10 <= len(message) <= 500:
            raise misfit("cancel needs a message of 10 to 500 characters.")
        after = (
            "Cancelled for good. Its owner and everyone who took work are "
            f"told why: {message}"
        )

        def save():
            return site_calls.call(
                user,
                post_order_cancel,
                order_id=order.pk,
                payload=CancelOrderRequest(reason=message),
            )

    else:
        raise SiteRefused(
            "Only order managers can cancel other pilots' orders."
        )
    return Plan(
        target=f"Industry order {order.pk}",
        before=_order_text(order),
        after=after,
        save=save,
        now=lambda: "cancelled",
        text=message,
    )


APPROVE = "The pilot approves it on the site: nothing happens before that. "

ORDER_TOOLS = (
    ChangeTool(
        "order_from_buyback",
        AgentArea.FREIGHT,
        "Fill in a purchase from buyback's stock. The preview has what is "
        "in stock and the total. " + APPROVE + "The pilot pays by contract "
        "in the game.",
        {
            "action": choice_of("What to do.", STOCK_ACTIONS),
            "paste": text(
                "What the pilot needs, one item a line with its amount. "
                "Minerals can be filled with ore.",
                MAX_PASTE_CHARS,
            ),
            "character": text(
                "The pilot's character who refines the ore, by name or id. "
                "Their main without it."
            ),
        },
        ("action", "paste"),
        "action",
        STOCK_ACTIONS,
        _plan_stock,
    ),
    ChangeTool(
        "order_lp",
        AgentArea.MARKET,
        "Fill in an order to buy LP from the alliance or sell LP to it, at "
        "the published price. get_lp has the prices, the ships and where LP "
        "can go. One order of each kind at a time. " + APPROVE,
        {
            "side": choice_of("What the pilot does.", LP_ACTIONS),
            "loyalty_point_id": whole_id("The LP, from get_lp's prices."),
            "quantity": {
                **COUNT,
                "description": "How much LP. Not needed for blueprints.",
            },
            "delivery": choice_of(
                "For buy: LP to a corporation, or blueprints to a character.",
                DELIVERIES,
            ),
            "ships": text(
                "For buy: the ships to build, one a line with its amount. "
                "Blueprints need it.",
                2000,
            ),
            "send_to": text(
                "For buy: the pilot's corporation (lp) or character "
                "(blueprints), by name or id."
            ),
            "speed": choice_of("For sell: standard without it.", TIERS),
            "character": text(
                "For sell: the pilot's character with the LP, by name or id."
            ),
            "corporation": text(
                "For sell, instead of character: the corporation whose LP "
                "wallet it comes from, by name or id. One the pilot's "
                "characters are in."
            ),
        },
        ("side", "loyalty_point_id"),
        "side",
        LP_ACTIONS,
        _plan_lp,
        ("side", "loyalty_point_id"),
    ),
    ChangeTool(
        "ask_a_refiner",
        AgentArea.INDUSTRY,
        "Send a member who refines for others the pilot's message on "
        "Discord. " + APPROVE,
        {
            "action": choice_of("What to do.", REFINER_ACTIONS),
            "refiner": text(
                "Who, by character name or id. They must refine for others."
            ),
            "message": text("In the pilot's own words.", 1000),
        },
        ("action", "refiner", "message"),
        "action",
        REFINER_ACTIONS,
        _plan_ask,
        ("action", "refiner"),
    ),
    ChangeTool(
        "place_industry_order",
        AgentArea.INDUSTRY,
        "Fill in a new industry order, or set the campaign of one. "
        + APPROVE
        + "A fit for each hull, a margin and a limit for each pilot are for "
        "the site's order form.",
        {
            "action": choice_of("What to do.", PLACE_ACTIONS),
            "order_id": whole_id(
                "For the campaign actions: the order, from "
                "list_industry_orders."
            ),
            "paste": text(
                "For place: what to build, one item a line with its amount.",
                20_000,
            ),
            "needed_by": text("For place: a date, like 2027-01-31.", 10),
            "location": text(
                "For place: where it is delivered, the staging or a place "
                "with Industry delivery on, by name or id."
            ),
            "contract_to": text(
                "For place: the pilot's character or corporation that gets "
                "the contract, by name."
            ),
            "character": text(
                "For place: who orders, by name or id. The main without it."
            ),
            "price": choice_of(
                "For place: what to pay. jita_split without it.", PRICES
            ),
            "campaign": text(
                "The campaign it supports, by name. Optional for place."
            ),
        },
        ("action",),
        "action",
        PLACE_ACTIONS,
        _plan_place_or_attach,
        ("action", "order_id"),
    ),
    ChangeTool(
        "cancel_industry_order",
        AgentArea.INDUSTRY,
        "Cancel an industry order: the pilot's own, or for Supply chiefs "
        "anyone's. It can't be brought back. " + APPROVE,
        {
            "action": choice_of("What to do.", CANCEL_ACTIONS),
            "order_id": whole_id("The order, from list_industry_orders."),
            "message": text(
                "For another pilot's order: why, for its owner and everyone "
                "who took work. 10 to 500 characters.",
                500,
            ),
        },
        ("action", "order_id"),
        "action",
        CANCEL_ACTIONS,
        _plan_cancel,
        ("action", "order_id"),
    ),
)
