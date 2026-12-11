from ninja import Router

from users.endpoints.get_account_deletion_summary import (
    router as get_account_deletion_summary_router,
)
from users.endpoints.get_me_gates import router as get_me_gates_router

router = Router(tags=["Authentication"])
router.add_router("", get_me_gates_router)
router.add_router("", get_account_deletion_summary_router)

__all__ = ["router"]
