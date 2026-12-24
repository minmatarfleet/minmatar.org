"""Sourcing: parts pilots buy ahead of time (docs/market-sourcing.md)."""

from ninja import Router

from market.endpoints.sourcing import (
    delete_claim,
    get_sourcing,
    post_claim,
    post_posting,
)

router = Router(tags=["Market"])

for module, view in (
    (get_sourcing, get_sourcing.get_sourcing),
    (post_posting, post_posting.post_posting),
    (post_claim, post_claim.post_claim),
    (delete_claim, delete_claim.delete_claim),
):
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(view)

__all__ = ["router"]
