"""Superuser configuration, the configuration log and chief tools."""

from ninja import Router

from tribes.endpoints.configuration.get_config_log import (
    router as get_config_log_router,
)
from tribes.endpoints.configuration.get_group_config import (
    router as get_group_config_router,
)
from tribes.endpoints.configuration.patch_group_about import (
    router as patch_group_about_router,
)
from tribes.endpoints.configuration.patch_group_rules import (
    router as patch_group_rules_router,
)
from tribes.endpoints.configuration.patch_tribe_settings import (
    router as patch_tribe_settings_router,
)
from tribes.endpoints.configuration.post_group_step_down import (
    router as post_group_step_down_router,
)
from tribes.endpoints.configuration.post_tribe_step_down import (
    router as post_tribe_step_down_router,
)
from tribes.endpoints.configuration.put_group_grant import (
    router as put_group_grant_router,
)
from tribes.endpoints.configuration.put_rank_lock import (
    router as put_rank_lock_router,
)
from tribes.endpoints.configuration.put_requirement_lock import (
    router as put_requirement_lock_router,
)

router = Router()
router.add_router("", get_group_config_router)
router.add_router("", patch_group_rules_router)
router.add_router("", put_group_grant_router)
router.add_router("", put_requirement_lock_router)
router.add_router("", put_rank_lock_router)
router.add_router("", get_config_log_router)
router.add_router("", patch_tribe_settings_router)
router.add_router("", patch_group_about_router)
router.add_router("", post_group_step_down_router)
router.add_router("", post_tribe_step_down_router)

__all__ = ["router"]
