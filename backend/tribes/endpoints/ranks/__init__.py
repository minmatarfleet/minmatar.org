"""A tribe group's ranks, edited by its chiefs (#3001), and who holds them (#3317)."""

from ninja import Router

from tribes.endpoints.ranks import (
    delete_group_rank,
    get_group_ranks,
    patch_group_rank,
    patch_membership_rank,
    post_group_rank,
)

# These share paths, so they go on one router: ninja answers 405 when a
# second router repeats a path with another method.
router = Router(tags=["Tribes"])
for endpoint in (
    get_group_ranks,
    post_group_rank,
    patch_group_rank,
    delete_group_rank,
    patch_membership_rank,
):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(router, endpoint.METHOD)(endpoint.PATH, **endpoint.ROUTE_SPEC)(
        view
    )

__all__ = ["router"]
