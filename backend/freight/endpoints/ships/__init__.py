"""The Freight page's Ships tab (docs/freight/ships.md)."""

from ninja import Router

from freight.endpoints.ships import (
    delete_ships_booking,
    get_manage_ships,
    get_ships,
    get_ships_offer,
    patch_manage_ships,
    patch_manage_ships_hauler,
    patch_ships_run,
    post_manage_ships_end,
    post_ships_booking,
    post_ships_booking_again,
    post_ships_booking_help,
    post_ships_run,
    post_ships_wait,
)

router = Router(tags=["Freight"])

# GET and PATCH share a path, so every view goes on one router.
_ENDPOINTS = (
    (delete_ships_booking, delete_ships_booking.delete_ships_booking),
    (get_ships, get_ships.get_ships),
    (get_ships_offer, get_ships_offer.get_ships_offer),
    (patch_ships_run, patch_ships_run.patch_ships_run),
    (post_ships_booking, post_ships_booking.post_ships_booking),
    (
        post_ships_booking_again,
        post_ships_booking_again.post_ships_booking_again,
    ),
    (post_ships_booking_help, post_ships_booking_help.post_ships_booking_help),
    (post_ships_run, post_ships_run.post_ships_run),
    (post_ships_wait, post_ships_wait.post_ships_wait),
    (get_manage_ships, get_manage_ships.get_manage_ships),
    (post_manage_ships_end, post_manage_ships_end.post_manage_ships_end),
    (patch_manage_ships, patch_manage_ships.patch_manage_ships),
    (
        patch_manage_ships_hauler,
        patch_manage_ships_hauler.patch_manage_ships_hauler,
    ),
)
for module, view in _ENDPOINTS:
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(view)

__all__ = ["router"]
