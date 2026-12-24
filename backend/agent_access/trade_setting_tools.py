"""Settings of the buyback, LP and industry (#3850, step 5).

Prices, what buyback takes and how a product is sourced wait for the group's
chiefs (``manage_hub.assistant_actions``), by the same price rules as freight
(setting_tools.py). A delivery location is changed right away.
"""

from __future__ import annotations

import copy

from audit.models import AuditEntry
from buyback.models import (
    BuybackAcceptedItem,
    BuybackContract,
    EveBuybackSettings,
)
from django.core.exceptions import ValidationError
from eveuniverse.models import EveType
from industry.endpoints.manage.patch_delivery_location import (
    patch_delivery_location,
)
from industry.endpoints.manage.post_delivery_location import (
    post_delivery_location,
)
from industry.endpoints.manage.schemas import (
    ManageLocationAdd,
    ManageLocationPatch,
)
from industry.helpers.order_manage import (
    location_row,
    locations_visible_to,
    manageable_locations,
)
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointPriceHistory,
    IndustryLpStoreOffer,
    IndustryProduct,
)
from industry.models.product import Strategy
from manage_hub.assistant_actions import ACTIONS
from manage_hub.assistant_requests import Ask

from . import site_calls
from .arguments import choice_of, misfit, need, text
from .industry_work_tools import right_away
from .models import AgentArea
from .price_rules import EVIDENCE_PROPERTY, About
from .rules import Action, ChangeTool, Plan, one_match
from .setting_tools import (
    BUYBACK_RATES,
    LP_PRICES,
    _plan as plan_setting,
    _units as units,
    _week_ago as week_ago,
)

BUYBACK_ITEM = "buyback.item"
STRATEGY = "industry.strategy"

VALUE = text(
    "The new value: a plain number in the field's unit (85 for 85%), or on "
    "or off.",
    40,
)


def _isk(value: float) -> str:
    return f"{value / 1_000_000:,.1f}M ISK"


# Buyback -------------------------------------------------------------------


def _buyback_contract(number: int) -> str | None:
    contract = BuybackContract.objects.filter(contract_id=number).first()
    if contract is None:
        return None
    return (
        f"Buyback contract {number}: {_isk(float(contract.price or 0))}, "
        f"{contract.status}"
    )


def _rates_lately(settings: EveBuybackSettings, name: str) -> list[tuple]:
    entries = AuditEntry.objects.filter(
        target_type="buyback.EveBuybackSettings",
        target_id=settings.pk,
        created_at__gte=week_ago(),
    ).order_by("pk")
    return [
        (row["old"], row["new"])
        for entry in entries
        for row in entry.changes or []
        if row["field"] == name
    ]


def _rate_effect(settings, name: str, value) -> list[str]:
    old = getattr(settings, name)
    if name == "ore_refine":
        return [
            f"Ore counts for {old * 100:.10g}% → {value * 100:.10g}% of the "
            "minerals in it"
        ]
    kind = "in demand" if name == "demand_jita_buy" else "in surplus"
    return [
        f"Items {kind} worth {worth}M ISK at Jita buy pay "
        f"{_isk(worth * 1e6 * old)} → {_isk(worth * 1e6 * value)}"
        for worth in (10, 100, 1000)
    ]


def _plan_rate(user, args: dict) -> Plan:
    name = need(args, "field", "rate")
    settings = EveBuybackSettings.load()
    accepted = dict(
        BuybackAcceptedItem.objects.filter(active=True).values_list(
            "eve_type_id", "eve_type__name"
        )
    )
    return plan_setting(
        user,
        BUYBACK_RATES,
        settings.pk,
        name,
        args,
        title=f"Buyback, {name}",
        lately=lambda row: _rates_lately(row, name),
        effect=_rate_effect,
        evidence=About(
            user,
            items=accepted,
            records={
                "contract": (
                    _buyback_contract,
                    "the number of a buyback contract",
                )
            },
        ),
    )


def _plan_item(user, args: dict) -> Plan:
    items = {
        str(row.eve_type_id): (row.eve_type.name, row)
        for row in BuybackAcceptedItem.objects.select_related(
            "eve_type"
        ).order_by("pk")
    }
    item = one_match("item", need(args, "item", "item"), items)
    return plan_setting(
        user,
        BUYBACK_ITEM,
        item.pk,
        "active",
        args,
        title=f"Buyback takes {item.eve_type.name}",
        evidence=About(user),
    )


def _plan_buyback(user, args: dict) -> Plan:
    return (_plan_rate if args["change"] == "rate" else _plan_item)(user, args)


BUYBACK_ACTIONS = {
    "rate": Action(
        (
            "What does a common sale pay a pilot before and after?",
            "Should the other rates change too?",
            "Did the pilot name this rate and this value?",
        ),
        setting=BUYBACK_RATES,
    ),
    "item": Action(
        (
            "Does an open industry order need this item?",
            "Did the pilot name this item?",
        ),
        setting=BUYBACK_ITEM,
    ),
}


# LP ------------------------------------------------------------------------

LP_TIERS = {
    "default_isk_per_lp": "standard",
    "sell_isk_per_lp": "selling",
    "conversion_fee_percent": "conversion_fee",
}
COMMON_LP = (50_000, 250_000, 1_000_000)


def _lp_lately(currency: IndustryLoyaltyPoint, name: str) -> list[tuple]:
    return list(
        IndustryLoyaltyPointPriceHistory.objects.filter(
            loyalty_point=currency,
            account=None,
            tier=LP_TIERS[name],
            changed_at__gte=week_ago(),
        )
        .order_by("pk")
        .values_list("old_isk_per_lp", "new_isk_per_lp")
    )


def _lp_effect(currency, name: str, value) -> list[str]:
    changed = copy.copy(currency)
    setattr(changed, name, value)
    if name == "conversion_fee_percent":
        return [
            f"The conversion fee goes from {currency.conversion_fee_percent}% "
            f"to {value}%"
        ]
    verb = "costs a buyer" if name == "sell_isk_per_lp" else "pays a seller"
    lines = [
        f"{lp:,} LP {verb} {_isk(lp * (getattr(currency, name) or 0))} → "
        f"{_isk(lp * value)}"
        for lp in COMMON_LP
    ]
    if changed.sell_isk_per_lp:
        lines.append(
            f"We pay {changed.default_isk_per_lp:,} and sell at "
            f"{changed.sell_isk_per_lp:,} ISK per LP"
        )
    return lines


def _lp_order(currency: IndustryLoyaltyPoint, number: int) -> str | None:
    states = IndustryLoyaltyPointMarketOrder.Status
    order = (
        IndustryLoyaltyPointMarketOrder.objects.filter(
            pk=number, loyalty_point=currency
        )
        .exclude(status=states.CANCELLED)
        .first()
    )
    if order is None:
        return None
    return (
        f"LP order {number}: {order.side} {order.quantity:,} LP at "
        f"{order.isk_per_lp:,} ISK per LP, {order.get_status_display()}"
    )


def _plan_lp_price(user, args: dict) -> Plan:
    currencies = {
        str(row.pk): (row.name, row)
        for row in IndustryLoyaltyPoint.objects.filter(
            is_active=True
        ).order_by("pk")
    }
    currency = one_match("LP", need(args, "lp", "price"), currencies)
    name = args["field"]
    items = dict(
        EveType.objects.filter(
            pk__in=IndustryLpStoreOffer.objects.filter(
                corporation_id=currency.corporation_id
            ).values("type_id")
        )
        .order_by("name")
        .values_list("pk", "name")
    )
    return plan_setting(
        user,
        LP_PRICES,
        currency.pk,
        name,
        args,
        title=f"{currency.name} LP, {name}",
        lately=lambda row: _lp_lately(row, name),
        effect=_lp_effect,
        evidence=About(
            user,
            items=items,
            records={
                "order": (
                    lambda number: _lp_order(currency, number),
                    "the number of an LP order that wasn't cancelled",
                )
            },
        ),
    )


LP_ACTIONS = {
    "price": Action(
        (
            "What does a pilot who sells or buys LP get before and after?",
            "Do we still sell for more than we pay?",
            "Did the pilot name this LP and this value?",
        ),
        setting=LP_PRICES,
    ),
}


# Industry ------------------------------------------------------------------

STRATEGY_ACTIONS = {
    "strategy": Action(
        (
            "What makes this the right way to source it?",
            "Do open orders use this product?",
            "Did the pilot name this product?",
        ),
        setting=STRATEGY,
    ),
}


def _plan_strategy(user, args: dict) -> Plan:
    # pylint: disable=unused-argument
    products = {
        str(row.eve_type_id): (row.eve_type.name, row)
        for row in IndustryProduct.objects.select_related("eve_type").order_by(
            "pk"
        )
    }
    product = one_match("product", need(args, "product", "strategy"), products)
    new, name = args["strategy"], product.eve_type.name
    changed = copy.copy(product)
    changed.strategy = new
    try:
        changed.clean()
    except ValidationError as error:
        raise misfit("; ".join(error.messages)) from error
    case = {
        "effect": [
            f"Build costs count {name} as {new} instead of {product.strategy}"
        ]
    }
    return Plan(
        target=f"How {name} is sourced",
        before=product.strategy,
        after=new,
        save=None,
        now=lambda: IndustryProduct.objects.get(pk=product.pk).strategy,
        about=case,
        old={"strategy": product.strategy},
        ask=Ask(STRATEGY, product.pk, {"strategy": new}, why=case),
    )


LOCATION_ACTIONS = {
    "add": right_away("Can the pilots who build dock there?"),
    "rename": right_away("Is this a name pilots will recognise?"),
    "switch_on": right_away("Can the pilots who build dock there?"),
    "switch_off": right_away(
        "Do open orders still deliver there? They keep it."
    ),
}


def _location_text(row: dict) -> str:
    state = "takes deliveries" if row["active"] else "off"
    return f"{row['short_name']}, {state}"


def _plan_location(user, args: dict) -> Plan:
    verb = args["change"]
    delivering = manageable_locations(user)
    choices = (
        locations_visible_to(user).exclude(
            pk__in=delivering.order_by().values("pk")
        )
        if verb == "add"
        else delivering
    )
    location = one_match(
        "location",
        need(args, "location", verb),
        {str(row.location_id): (row.location_name, row) for row in choices},
    )

    def read() -> dict:
        return location_row(type(location).objects.get(pk=location.pk))

    row = read()
    short_name = " ".join(args.get("short_name", "").split()) or None
    if verb == "rename":
        short_name = need(args, "short_name", verb)
    elif short_name and verb != "add":
        raise misfit(f"{verb} takes no short_name: rename does that.")
    after = {
        **row,
        "short_name": " ".join((short_name or row["short_name"]).split()),
        "active": {"rename": row["active"], "switch_off": False}.get(
            verb, True
        ),
    }

    def save():
        if verb == "add":
            site_calls.call(
                user,
                post_delivery_location,
                payload=ManageLocationAdd(
                    location_id=location.pk, short_name=short_name
                ),
            )
            return
        site_calls.call(
            user,
            patch_delivery_location,
            location_id=location.pk,
            payload=ManageLocationPatch(
                short_name=short_name,
                active=None if verb == "rename" else after["active"],
            ),
        )

    return Plan(
        target=f"Delivery location {location.location_name}",
        before=_location_text(row),
        after=_location_text(after),
        save=save,
        now=lambda: _location_text(read()),
        about={"orders_that_deliver_there": row["order_count"]},
        text=short_name or "",
        old={
            "short_name": location.short_name,
            "industry_delivery": location.industry_delivery,
        },
    )


TRADE_SETTING_TOOLS = (
    ChangeTool(
        "change_buyback",
        AgentArea.FREIGHT,
        "Ask for a change to the buyback: a rate, switching it on or off, or "
        "whether it takes an item. One value a call. A rate needs evidence. "
        "It goes on a draft for the Mining chiefs, and send_request sends "
        "it. It never pays or accepts a contract.",
        {
            "change": choice_of(
                "rate for a rate or the whole buyback, item for one item.",
                BUYBACK_ACTIONS,
            ),
            "field": choice_of(
                f"For rate: {units(BUYBACK_RATES)}.",
                ACTIONS[BUYBACK_RATES].fields,
            ),
            "item": text("For item: its name, as buyback lists it."),
            "value": VALUE,
            "evidence": {
                **EVIDENCE_PROPERTY,
                "description": "What the new rate rests on, by number, with "
                "commas between: contract 123456 (a buyback contract) or "
                "price 34 (an item's type id). A big step needs two, not "
                "both prices.",
            },
        },
        ("change", "value"),
        "change",
        BUYBACK_ACTIONS,
        _plan_buyback,
        ("change", "field", "item"),
    ),
    ChangeTool(
        "change_lp_price",
        AgentArea.MARKET,
        "Ask for a change to what we pay or ask for one kind of LP, or "
        "whether we buy or sell it. One value a call. A price needs "
        "evidence. It goes on a draft for the LP chiefs, and send_request "
        "sends it. It never settles an order.",
        {
            "change": choice_of("What changes: a price.", LP_ACTIONS),
            "lp": text("The LP, by name, as get_lp lists it."),
            "field": choice_of(
                f"Which value: {units(LP_PRICES)}. default_isk_per_lp is "
                "what we pay.",
                ACTIONS[LP_PRICES].fields,
            ),
            "value": VALUE,
            "evidence": {
                **EVIDENCE_PROPERTY,
                "description": "What the new price rests on, by number, with "
                "commas between: order 123 (an LP order) or price 17887 (the "
                "type id of something its LP store sells). A big step needs "
                "two, not both prices.",
            },
        },
        ("change", "lp", "field", "value"),
        "change",
        LP_ACTIONS,
        _plan_lp_price,
        ("lp", "field"),
    ),
    ChangeTool(
        "change_product_strategy",
        AgentArea.INDUSTRY,
        "Ask for a change to how the alliance sources a product, which "
        "changes its build cost. It goes on a draft for a chief, and "
        "send_request sends it.",
        {
            "change": choice_of(
                "What changes: the strategy.", STRATEGY_ACTIONS
            ),
            "product": text("The product, by name, as get_product lists it."),
            "strategy": choice_of("How it is sourced.", Strategy.values),
        },
        ("change", "product", "strategy"),
        "change",
        STRATEGY_ACTIONS,
        _plan_strategy,
        ("product",),
    ),
    ChangeTool(
        "change_delivery_location",
        AgentArea.INDUSTRY,
        "Change where industry orders deliver: add a location the site "
        "knows, give it a short name, or switch it on or off.",
        {
            "change": choice_of("What to do.", LOCATION_ACTIONS),
            "location": text("The location, by name or id."),
            "short_name": text(
                "For rename, and for add if it needs one: 32 characters at "
                "most.",
                32,
            ),
        },
        ("change", "location"),
        "change",
        LOCATION_ACTIONS,
        _plan_location,
        ("change", "location"),
    ),
)
