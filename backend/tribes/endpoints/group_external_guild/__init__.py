"""A tribe group's secondary Discord server, set from the site (#3001)."""

from ninja import Router

from tribes.endpoints.group_external_guild import (
    get_group_external_guild,
    get_group_external_guild_bot_connect,
    get_group_external_guild_options,
    put_group_external_guild,
)

# GET and PUT share a path, so they go on one router: ninja answers 405
# when a second router repeats a path with another method.
router = Router(tags=["Tribes"])
for endpoint in (
    get_group_external_guild,
    get_group_external_guild_bot_connect,
    get_group_external_guild_options,
    put_group_external_guild,
):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(router, endpoint.METHOD)(endpoint.PATH, **endpoint.ROUTE_SPEC)(
        view
    )

__all__ = ["router"]
