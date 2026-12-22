from ninja import Router

from users.endpoints.get_account_deletion_summary import (
    router as get_account_deletion_summary_router,
)
from users.endpoints.get_me_gates import router as get_me_gates_router
from users.endpoints.post_connect_code import (
    router as post_connect_code_router,
)
from users.endpoints.post_sign_out_everywhere import (
    router as post_sign_out_everywhere_router,
)

router = Router(tags=["Authentication"])
router.add_router("", get_me_gates_router)
router.add_router("", get_account_deletion_summary_router)
router.add_router("", post_sign_out_everywhere_router)
router.add_router("", post_connect_code_router)

__all__ = ["router"]
