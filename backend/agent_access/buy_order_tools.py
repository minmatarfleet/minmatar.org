"""The pilot's own fitting buy orders: a shopping list of fits to put
together (#3850, step 5).

Saved by the website's own endpoints, so only an order's owner changes it.
Nothing is bought here: the pilot buys in the game.
"""

from __future__ import annotations

from django.db import transaction

from eveuniverse.models import EveType
from fittings.models import EveFitting
from groups.helpers.feature_access import can_use_feature
from market.endpoints.fitting_buy_orders.delete_line import (
    delete_fitting_buy_line,
)
from market.endpoints.fitting_buy_orders.get_order import (
    get_fitting_buy_order,
)
from market.endpoints.fitting_buy_orders.get_orders import (
    get_fitting_buy_orders,
)
from market.endpoints.fitting_buy_orders.patch_order import (
    PatchFittingBuyOrderRequest,
    patch_fitting_buy_order,
)
from market.endpoints.fitting_buy_orders.post_landed_prices import (
    LandedPricesRequest,
    post_fitting_buy_landed_prices,
)
from market.endpoints.fitting_buy_orders.post_line import (
    UpsertFittingBuyLineRequest,
    post_fitting_buy_line,
)
from market.endpoints.fitting_buy_orders.post_order import (
    CreateFittingBuyOrderRequest,
    post_fitting_buy_order,
)
from market.endpoints.fitting_buy_orders.post_order_swap import (
    ApplyOrderSwapRequest,
    post_fitting_buy_order_swap,
)
from market.endpoints.fitting_buy_orders.put_allocations import (
    PutAllocationsRequest,
    put_fitting_buy_allocations,
)
from market.helpers.fitting_buy_allocations import set_allocations
from market.helpers.fitting_buy_prices import apply_landed_prices
from market.helpers.fitting_buy_swap import apply_swap_on_order
from market.models.fitting_buy_order import FittingBuyOrder

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .industry_work_tools import (
    COUNT,
    MOST_SHOWN,
    ON_OFF,
    marked,
    number,
    parse_paste,
    pasted_list,
    read_paste,
    right_away,
)
from .models import AgentArea
from .rules import ChangeTool, Plan, one_match
from .site_calls import SiteRefused

CREATE = "market.fitting_buy_orders.create"

ORDER_ACTIONS = {
    "start": right_away("Did the pilot ask for a new order with this fit?"),
    "set_fit": right_away("Did the pilot name this fit and this amount?"),
    "remove_fit": right_away("Did the pilot say to take this fit off?"),
    "swap_module": right_away(
        "Is the replacement one the pilot agreed to?",
        "Does it do the same job on every fit it changes?",
    ),
    "split_module": right_away(
        "Did the pilot agree to these amounts of each module?"
    ),
    "paste_stock": right_away(
        "Is this everything the pilot has? It replaces the list there now."
    ),
    "paste_prices": right_away("Are these the prices the pilot paid?"),
    "count_hulls": right_away(
        "Did the pilot say whether they buy the hulls too?"
    ),
}


def _my_order(user, order_id: int) -> FittingBuyOrder:
    """Their own, also for staff, who may change any order on the site."""
    site_calls.call(user, get_fitting_buy_order, order_id=order_id)
    order = FittingBuyOrder.objects.get(pk=order_id)
    if order.owner_id != user.pk:
        raise SiteRefused("Only the order owner can modify this order.")
    return order


class _TriedOut(Exception):
    """Takes the trial back."""


def _tried(change, seen):
    """What `seen` answers once `change` is made. Saves nothing."""
    found = None
    try:
        with transaction.atomic():
            change()
            found = seen()
            raise _TriedOut
    except _TriedOut:
        pass
    return found


def _fits(order_id: int) -> dict[str, dict]:
    """Each line of the order, by its id."""
    return {
        str(line.pk): {
            "line_id": line.pk,
            "fitting_id": line.fitting_id,
            "name": (
                line.fitting.name if line.fitting_id else line.custom_name
            )
            or "Pasted fit",
            "quantity": line.quantity,
            "swaps": line.swaps or [],
            "swapped": line.swap_hull_qty,
        }
        for line in FittingBuyOrder.objects.get(pk=order_id)
        .lines.select_related("fitting")
        .order_by("sort_order", "id")
    }


def _fits_text(order_id: int) -> str:
    return (
        ", ".join(
            f"{row['quantity']:,} × {row['name']}"
            for row in _fits(order_id).values()
        )
        or "no fits"
    )


def _names(type_ids) -> dict[int, str]:
    return dict(
        EveType.objects.filter(pk__in=set(type_ids)).values_list("pk", "name")
    )


def _swaps_text(order_id: int) -> str:
    fits = [row for row in _fits(order_id).values() if row["swaps"]]
    names = _names(
        swap[key]
        for row in fits
        for swap in row["swaps"]
        for key in ("preferred_type_id", "substitute_type_id")
    )

    def of(row: dict) -> str:
        swaps = ", ".join(
            f"{names.get(swap['preferred_type_id'], 'a module')} → "
            f"{names.get(swap['substitute_type_id'], 'a module')}"
            for swap in row["swaps"]
        )
        many = row["quantity"] if row["swapped"] is None else row["swapped"]
        return f"{row['name']} ({many:,} of {row['quantity']:,}): {swaps}"

    return "; ".join(of(row) for row in fits) or "no swaps"


def _module(name: str) -> EveType:
    """The item with this name or id."""
    name = name.strip()
    found = (
        EveType.objects.filter(pk=int(name))
        if name.isascii() and name.isdigit() and len(name) < 10
        else EveType.objects.filter(name__iexact=name)
    )
    item = found.first()
    if item is None:
        raise misfit(f"No item is called “{name[:80]}”.")
    return item


def _items(order: FittingBuyOrder) -> dict[str, tuple]:
    return {
        str(row.eve_type_id): (row.eve_type.name, row.eve_type)
        for row in order.items.select_related("eve_type").order_by("pk")
    }


def _listed_module(order: FittingBuyOrder, args: dict, verb: str) -> EveType:
    return one_match(
        "module on the order", need(args, "module", verb), _items(order)
    )


# One plan for each action ------------------------------------------------


def _fitting(args: dict, verb: str) -> EveFitting:
    fitting = EveFitting.objects.filter(
        pk=number(args, "fitting_id", verb)
    ).first()
    if fitting is None:
        raise misfit("There is no fit with that fitting_id.")
    return fitting


def _plan_start(user, args: dict) -> Plan:
    if not can_use_feature(user, CREATE):
        raise SiteRefused("Only alliance and associate members start orders.")
    fitting = _fitting(args, "start")
    quantity = number(args, "quantity", "start")

    def orders() -> int:
        site_calls.call(user, get_fitting_buy_orders)
        return FittingBuyOrder.objects.filter(owner=user).count()

    before = orders()
    payload = CreateFittingBuyOrderRequest(
        lines=[{"fitting_id": fitting.pk, "quantity": quantity}]
    )
    return Plan(
        target="Your fitting buy orders",
        before=f"{before} orders",
        after=f"{before + 1} orders",
        save=lambda: site_calls.call(
            user, post_fitting_buy_order, payload=payload
        ),
        now=lambda: f"{orders()} orders",
        about={"starts_with": f"{quantity:,} × {fitting.name}"},
    )


def _plan_fit(order, user, args: dict) -> dict:
    verb = args["action"]
    fitting = _fitting(args, verb)
    payload = UpsertFittingBuyLineRequest(
        fitting_id=fitting.pk, quantity=number(args, "quantity", verb)
    )
    fits = [
        (row["fitting_id"], row["name"], row["quantity"])
        for row in _fits(order.pk).values()
    ]
    if fitting.pk not in {pk for pk, _, _ in fits}:
        fits.append((fitting.pk, fitting.name, 0))
    return {
        "name": "fits",
        "now": lambda: _fits_text(order.pk),
        "after": ", ".join(
            f"{payload.quantity if pk == fitting.pk else many:,} × {name}"
            for pk, name, many in fits
        ),
        "save": lambda: site_calls.call(
            user, post_fitting_buy_line, order_id=order.pk, payload=payload
        ),
    }


def _plan_remove(order, user, args: dict) -> dict:
    fits = _fits(order.pk)
    line = one_match(
        "fit",
        need(args, "fit", "remove_fit"),
        {key: (row["name"], row) for key, row in fits.items()},
    )
    return {
        "name": "fits",
        "now": lambda: _fits_text(order.pk),
        "after": ", ".join(
            f"{row['quantity']:,} × {row['name']}"
            for row in fits.values()
            if row is not line
        )
        or "no fits",
        "save": lambda: site_calls.call(
            user,
            delete_fitting_buy_line,
            order_id=order.pk,
            line_id=line["line_id"],
        ),
        "about": {"goes_with_it": f"{len(line['swaps'])} swaps on this fit"},
    }


def _plan_swap(order, user, args: dict) -> dict:
    module = _listed_module(order, args, "swap_module")
    other = _module(need(args, "replacement", "swap_module"))
    if other.pk == module.pk:
        raise misfit("module and replacement are the same.")
    types = {
        "preferred_type_id": module.pk,
        "substitute_type_id": other.pk,
    }

    def seen() -> str:
        return _swaps_text(order.pk)

    return {
        "name": "swaps",
        "now": seen,
        "after": _tried(lambda: apply_swap_on_order(order, **types), seen),
        "save": lambda: site_calls.call(
            user,
            post_fitting_buy_order_swap,
            order_id=order.pk,
            payload=ApplyOrderSwapRequest(**types),
        ),
    }


def _shares(args: dict) -> list[dict]:
    """ "Damage Control I x 4; Damage Control II x 6"."""
    lines = args.get("paste", "").replace(";", "\n")
    if not lines.strip():
        return []
    found, unknown = read_paste({"paste": lines}, "split_module")
    if unknown:
        raise misfit(f"No item is called “{unknown[0][:80]}”.")
    return [
        {"type_id": row["type_id"], "qty": row["quantity"]} for row in found
    ]


def _plan_split(order, user, args: dict) -> dict:
    module = _listed_module(order, args, "split_module")
    entries = _shares(args)

    def seen() -> str:
        fresh = FittingBuyOrder.objects.get(pk=order.pk)
        shares = (fresh.shopping_allocations or {}).get(str(module.pk)) or []
        names = _names(int(row["type_id"]) for row in shares)
        return (
            ", ".join(
                f"{row['qty']:,} × {names.get(int(row['type_id']), 'an item')}"
                for row in shares
            )
            or "not split"
        )

    def split():
        try:
            set_allocations(
                FittingBuyOrder.objects.get(pk=order.pk),
                preferred_type_id=module.pk,
                entries=entries,
            )
        except ValueError as error:
            raise SiteRefused(str(error)) from error

    return {
        "name": f"what is bought for {module.name}",
        "now": seen,
        "after": _tried(split, seen),
        "save": lambda: site_calls.call(
            user,
            put_fitting_buy_allocations,
            order_id=order.pk,
            payload=PutAllocationsRequest(
                preferred_type_id=module.pk, entries=entries
            ),
        ),
    }


def _patch(order, user, **values):
    return lambda: site_calls.call(
        user,
        patch_fitting_buy_order,
        order_id=order.pk,
        payload=PatchFittingBuyOrderRequest(**values),
    )


def _plan_stock(order, user, args: dict) -> dict:
    lines, unknown = read_paste(args, "paste_stock")

    def seen() -> str:
        fresh = FittingBuyOrder.objects.get(pk=order.pk)
        return pasted_list(parse_paste(fresh.stock_paste)[0], "no list")

    return {
        "name": "what you have already",
        "now": seen,
        "after": pasted_list(lines, "no list"),
        "save": _patch(order, user, stock_paste=args["paste"]),
        "about": {
            "items": lines[:MOST_SHOWN],
            "not_recognised": unknown[:MOST_SHOWN],
        },
        "old": {"stock_paste": order.stock_paste},
    }


def _paid(order_id: int) -> list[dict]:
    return [
        {
            "type_id": row.eve_type_id,
            "name": row.eve_type.name,
            "price": f"{row.unit_price:.2f}",
        }
        for row in FittingBuyOrder.objects.get(pk=order_id)
        .items.select_related("eve_type")
        .order_by("eve_type__name")
        if row.unit_price is not None
    ]


def _prices_text(rows: list[dict]) -> str:
    """Short, and other words when any price is another."""
    if not rows:
        return "none"
    pairs = [[row["type_id"], row["price"]] for row in rows]
    return f"prices of {len(rows)} items (list {marked(pairs)})"


def _plan_prices(order, user, args: dict) -> dict:
    paste = need(args, "paste", "paste_prices")
    unknown: list[str] = []

    def paid():
        unknown.extend(apply_landed_prices(order, paste)[1])

    def seen() -> str:
        return _prices_text(_paid(order.pk))

    prices = _tried(paid, lambda: _paid(order.pk))
    return {
        "name": "prices paid for each",
        "now": seen,
        "after": _prices_text(prices),
        "save": lambda: site_calls.call(
            user,
            post_fitting_buy_landed_prices,
            order_id=order.pk,
            payload=LandedPricesRequest(paste=paste),
        ),
        "about": {
            "prices": prices,
            "not_on_the_order": unknown[:MOST_SHOWN],
        },
        "old": {"unit_prices": _paid(order.pk)},
    }


def _plan_hulls(order, user, args: dict) -> dict:
    switch = ON_OFF[need(args, "switch", "count_hulls")]

    def seen() -> str:
        fresh = FittingBuyOrder.objects.get(pk=order.pk)
        return "on" if fresh.include_hull else "off"

    return {
        "name": "hulls on the shopping list",
        "now": seen,
        "after": "on" if switch else "off",
        "save": _patch(order, user, include_hull=switch),
    }


PLANS = {
    "set_fit": _plan_fit,
    "remove_fit": _plan_remove,
    "swap_module": _plan_swap,
    "split_module": _plan_split,
    "paste_stock": _plan_stock,
    "paste_prices": _plan_prices,
    "count_hulls": _plan_hulls,
}


def _plan_order(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "start":
        return _plan_start(user, args)
    order = _my_order(user, number(args, "order_id", verb))
    change = PLANS[verb](order, user, args)
    return Plan(
        target=f"Fitting buy order {order.pk}, {change['name']}",
        before=change["now"](),
        after=change["after"],
        save=change["save"],
        now=change["now"],
        about=change.get("about", {}),
        old={
            "fits": list(_fits(order.pk).values()),
            "allocations": order.shopping_allocations,
            "include_hull": order.include_hull,
            **change.get("old", {}),
        },
    )


BUY_ORDER_TOOLS = (
    ChangeTool(
        "change_market_order",
        AgentArea.MARKET,
        "The pilot's own fitting buy orders, a shopping list of fits: start "
        "one, change its fits, swap or split a module that is short, and "
        "paste what they have or paid. get_market, sections fitting_orders "
        "and fitting_order, has them. It buys nothing, and deleting an "
        "order is for the pilot, on the site.",
        {
            "action": choice_of("What to do.", ORDER_ACTIONS),
            "order_id": whole_id("The order. Not for start."),
            "fitting_id": whole_id("For start and set_fit: the fit."),
            "quantity": {
                **COUNT,
                "description": "For start and set_fit: how many ships in "
                "all.",
            },
            "fit": text("For remove_fit: the fit on the order, by name."),
            "module": text(
                "For swap_module and split_module: the module on the order, "
                "by name."
            ),
            "replacement": text(
                "For swap_module: what to buy instead, by its full name."
            ),
            "paste": text(
                "For paste_stock: items with amounts, as copied from the "
                "game. For paste_prices: items with what was paid. For "
                "split_module: how many of each to buy, one a line, such as "
                "Damage Control I x 4. Without it, the split is undone.",
                20_000,
            ),
            "switch": choice_of(
                "For count_hulls: whether the hulls are on the list.", ON_OFF
            ),
        },
        ("action",),
        "action",
        ORDER_ACTIONS,
        _plan_order,
        ("action", "order_id"),
    ),
)
