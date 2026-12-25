"""Ship order and sourcing notification types (docs/ship-orders.md,
docs/market-sourcing.md).

The texts are written in ``market.ship_orders.messages`` and
``market.sourcing.messages``.
"""

from __future__ import annotations

from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register
from notifications.types.written import render_written


def _type(key: str, label: str, description: str) -> NotificationType:
    return register(
        NotificationType(
            key=key,
            feature="market",
            label=label,
            description=description,
            channels=(
                NotificationChannel.WEB,
                NotificationChannel.DISCORD,
            ),
            defaults={
                NotificationChannel.WEB: True,
                NotificationChannel.DISCORD: True,
            },
            render=render_written,
        )
    )


SHIP_ORDERS_BUYER = _type(
    "market.ship_orders.buyer",
    "When my ship order moves",
    "Tell me when a supplier takes my ship order, when its contract is up "
    "and when it ends.",
)
SHIP_ORDERS_SUPPLIER = _type(
    "market.ship_orders.supplier",
    "When someone orders ships",
    "Tell me about new ship orders, and what happens to the ones I supply.",
)
SOURCING_CLAIMS = _type(
    "market.sourcing",
    "When my sourcing claim needs me",
    "Remind me before a claim ends, and tell me when my contract isn't right.",
)
