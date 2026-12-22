"""POST /sign-out-everywhere - end every session of the signed-in user."""

from django.utils import timezone
from ninja import Router

from authentication import AuthBearer
from users.models import UserSignOut

router = Router(tags=["Authentication"])


@router.post(
    "/sign-out-everywhere",
    auth=AuthBearer(),
    response={204: None},
    summary="Sign out of every browser, app and device",
    description=(
        "Every sign-in token issued until now stops working, including the "
        "one that made this call. Signing in again issues a new one."
    ),
)
def post_sign_out_everywhere(request):
    UserSignOut.objects.update_or_create(
        user=request.user,
        defaults={"tokens_valid_after": timezone.now()},
    )
    return 204, None
