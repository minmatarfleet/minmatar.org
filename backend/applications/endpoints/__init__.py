"""Applications endpoints, one module per route (composed into
applications.router)."""

from ninja import Router

from applications.endpoints import (
    get_application_activity,
    get_associate_checks,
    get_associate_request,
    get_associates,
    get_my_application,
    get_recruits,
    post_associate,
    post_associate_action,
    post_associate_discord_action,
    post_move_application,
)

router = Router(tags=["Applications"])

for module in (
    get_application_activity,
    get_my_application,
    get_recruits,
    post_move_application,
    get_associates,
    post_associate,
    get_associate_checks,
    get_associate_request,
    post_associate_action,
    post_associate_discord_action,
):
    handler = getattr(module, module.__name__.rsplit(".", 1)[1])
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(handler)
