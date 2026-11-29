"""A tribe group's qualification requirements, edited by its chiefs (#3001)."""

from ninja import Router

from tribes.endpoints.requirements import (
    delete_group_requirement,
    get_group_requirements,
    post_group_requirement,
    put_group_requirement,
)

# These share paths, so they go on one router: ninja answers 405 when a
# second router repeats a path with another method.
router = Router(tags=["Tribes"])
for endpoint in (
    get_group_requirements,
    post_group_requirement,
    put_group_requirement,
    delete_group_requirement,
):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(router, endpoint.METHOD)(endpoint.PATH, **endpoint.ROUTE_SPEC)(
        view
    )

__all__ = ["router"]
