"""Pilot achievements: stamps, positions and the pages that show them."""

from ninja import Router

from achievements.endpoints.get_me import router as get_me_router
from achievements.endpoints.get_pilot import router as get_pilot_router
from achievements.endpoints.get_pilot_deployment import (
    router as get_pilot_deployment_router,
)

router = Router(tags=["Achievements"])
router.add_router("", get_me_router)
router.add_router("", get_pilot_router)
router.add_router("", get_pilot_deployment_router)
