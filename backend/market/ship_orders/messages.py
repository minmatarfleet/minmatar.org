"""The direct messages about ship orders."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser, User
from django.db import transaction

from app.links import site_url
from groups.helpers.feature_access import pilots_given_feature
from market.models import ShipOrder
from market.ship_orders import pricing
from notifications.discord_format import escape_markdown
from notifications.service import notify_users

FEATURE = "market.ship_orders"
BUYER = "market.ship_orders.buyer"
SUPPLIER = "market.ship_orders.supplier"
ORDERS_URL = "/market/ship-orders/yours/"
SUPPLY_URL = "/market/ship-orders/supply/"
ORDER_URL = "/market/ship-orders/"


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
        idempotency_key=f"ship_order:{key}",
        stagger_rate_limited_channels=len(users) > 1,
    )


def place(order: ShipOrder) -> str:
    """What the page calls the destination, also after it left the list."""
    names = pricing.freight_places()
    return (
        names.get(order.destination_id) or order.destination.solar_system_name
    )


def _count(order: ShipOrder) -> str:
    ships = sum(line.quantity for line in order.lines.all())
    return "1 ship" if ships == 1 else f"{ships} ships"


def _to(order: ShipOrder) -> str:
    return f"{_count(order)} to {place(order)}"


def _name(character) -> str:
    return (
        escape_markdown(character.character_name) if character else "Someone"
    )


def _stamp(moment) -> int:
    """Tells one round of an order from the next in a message's key."""
    return int(moment.timestamp() * 1_000_000) if moment else 0


# To suppliers


def queue_suppliers(order: ShipOrder, but=None) -> None:
    """In a task: there can be hundreds of them."""
    # pylint: disable-next=import-outside-toplevel
    from market.tasks import tell_ship_suppliers

    order_id, but_id = order.pk, but.pk if but else None
    transaction.on_commit(lambda: tell_ship_suppliers.delay(order_id, but_id))


def tell_suppliers(order: ShipOrder, but_id: int | None = None) -> None:
    """Everyone with the feature who may see the place, except the buyer."""
    ids = pilots_given_feature(FEATURE) - {order.buyer_id}
    ids.discard(but_id)
    users = list(User.objects.filter(pk__in=ids))
    if not _sees_place(AnonymousUser(), order):
        # Only some may see the route, so ask for each.
        users = [user for user in users if _sees_place(user, order)]
    _send(
        users,
        SUPPLIER,
        f"New ship order: {_to(order)}",
        f"{_name(order.character)} ordered {_to(order)}. "
        f"You make **{order.supplier_isk:,} ISK**.",
        "See the order",
        SUPPLY_URL,
        f"{order.pk}:open:{_stamp(order.opened_at)}",
    )


def _sees_place(user, order: ShipOrder) -> bool:
    return any(
        row.location.location_id == order.destination_id
        for row in pricing.destinations(user)
    )


def tell_problem(order: ShipOrder, contract_id: int) -> None:
    _send(
        [order.supplier],
        SUPPLIER,
        "Your contract doesn't match the order",
        f"The contract for {_name(order.character)} isn't right, so we "
        "haven't told them about it. The page says what to change.",
        "See what's wrong",
        SUPPLY_URL,
        f"{order.pk}:problem:{contract_id}:{order.problem}",
    )


def tell_accepted(order: ShipOrder) -> None:
    _send(
        [order.supplier],
        SUPPLIER,
        "Your ships were accepted",
        f"{_name(order.character)} accepted {_to(order)}.",
        "See open orders",
        SUPPLY_URL,
        f"{order.pk}:accepted",
    )


def tell_cancelled(order: ShipOrder) -> None:
    _send(
        [order.supplier],
        SUPPLIER,
        "A ship order was cancelled",
        f"{_name(order.character)} cancelled {_to(order)}, which was days "
        "late. The ships are yours to sell.",
        "See open orders",
        SUPPLY_URL,
        f"{order.pk}:cancelled",
    )


def tell_buyer_left(order: ShipOrder) -> None:
    _send(
        [order.supplier],
        SUPPLIER,
        "A ship order was cancelled",
        f"{_name(order.character)} left, so the order for {_to(order)} "
        "ended. The ships are yours to sell.",
        "See open orders",
        SUPPLY_URL,
        f"{order.pk}:buyer_left",
    )


def tell_released(order: ShipOrder) -> None:
    _send(
        [order.supplier],
        SUPPLIER,
        "The ships are yours again",
        f"{_name(order.character)} didn't accept {_to(order)}. "
        "You can sell the ships.",
        "See open orders",
        SUPPLY_URL,
        f"{order.pk}:released:supplier",
    )
    _send(
        [order.buyer],
        BUYER,
        "Your ship order ended",
        f"The contract for {_to(order)} wasn't accepted, so the supplier "
        "can sell the ships.",
        "Order ships",
        ORDER_URL,
        f"{order.pk}:released:buyer",
    )


# To buyers


def tell_taken(order: ShipOrder) -> None:
    _send(
        [order.buyer],
        BUYER,
        "A supplier has your ship order",
        f"{_name(order.supplier_character)} is supplying {_to(order)}, "
        f"ready about {day(order.ready_on)}.",
        "See your order",
        ORDERS_URL,
        f"{order.pk}:taken:{_stamp(order.taken_at)}",
    )


def tell_given_back(order: ShipOrder, supplier: str) -> None:
    _send(
        [order.buyer],
        BUYER,
        "Your ship order needs a new supplier",
        f"{escape_markdown(supplier)} can't supply {_to(order)}. It is open "
        "for other suppliers again, at the same price.",
        "See your order",
        ORDERS_URL,
        f"{order.pk}:given_back:{_stamp(order.opened_at)}",
    )


def tell_ready(order: ShipOrder) -> None:
    body = (
        f"{_name(order.supplier_character)} sent you a contract for "
        f"{_to(order)}: **{order.price:,} ISK**. "
        f"Accept it by {day(order.accept_by)}."
    )
    if order.missing:
        body += f" It is missing {escape_markdown(order.missing)}."
    _send(
        [order.buyer],
        BUYER,
        "Your ships are ready",
        body,
        "See your order",
        ORDERS_URL,
        f"{order.pk}:ready:{order.contract_id}",
    )


def tell_lapsed(order: ShipOrder) -> None:
    _send(
        [order.buyer],
        BUYER,
        "Nobody took your ship order",
        f"No supplier took {_to(order)}, so it ended. You can order again "
        "at today's price.",
        "Order ships",
        ORDER_URL,
        f"{order.pk}:lapsed",
    )
