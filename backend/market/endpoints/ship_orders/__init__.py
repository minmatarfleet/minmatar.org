"""Ship orders: fitted ships ordered to a place (docs/ship-orders.md)."""

from ninja import Router

from market.endpoints.ship_orders import (
    delete_ship_order,
    get_ship_orders,
    get_ship_orders_mine,
    get_ship_orders_supply,
    patch_ship_order,
    post_ship_order_open,
    post_ship_orders,
)

router = Router(tags=["Market"])

# GET and POST, and PATCH and DELETE, share a path, so every view goes on one
# router.
_ENDPOINTS = (
    (get_ship_orders, get_ship_orders.get_ship_orders),
    (get_ship_orders_mine, get_ship_orders_mine.get_ship_orders_mine),
    (get_ship_orders_supply, get_ship_orders_supply.get_ship_orders_supply),
    (post_ship_orders, post_ship_orders.post_ship_orders),
    (delete_ship_order, delete_ship_order.delete_ship_order),
    (patch_ship_order, patch_ship_order.patch_ship_order),
    (post_ship_order_open, post_ship_order_open.post_ship_order_open),
)
for module, view in _ENDPOINTS:
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(view)

__all__ = ["router"]
