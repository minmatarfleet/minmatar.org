from ninja import Router

from help_tickets.endpoints.post_build_application_discord_confirm import (
    router as post_build_application_discord_confirm_router,
)

router = Router(tags=["Help tickets"])
router.add_router("", post_build_application_discord_confirm_router)
