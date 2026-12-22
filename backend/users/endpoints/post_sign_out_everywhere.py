"""POST /sign-out-everywhere - end every session of the signed-in user."""

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone
from ninja import Router

from agent_access.oauth import revoke_all_for_user
from authentication import AuthBearer
from subscriptions.models import UserSubscription
from users.models import UserSignOut

logger = logging.getLogger(__name__)

router = Router(tags=["Authentication"])


def _set_cutoff(user) -> None:
    now = timezone.now()
    try:
        with transaction.atomic():
            UserSignOut.objects.update_or_create(
                user=user, defaults={"tokens_valid_after": now}
            )
    except IntegrityError:
        # A double submit created the row first: move its cutoff instead.
        UserSignOut.objects.filter(user=user).update(tokens_valid_after=now)


def _end_django_sessions(user) -> None:
    """Django sessions (admin, the AI-app consent page) end when the
    password hash changes. Pilots sign in with Discord and have no password
    (an empty one, or an unusable one), so a fresh unusable one changes
    nothing else. Django counts an empty password as usable."""
    if user.password and user.has_usable_password():
        logger.warning(
            "Sign out everywhere left the Django sessions of user %s: "
            "they have a password",
            user.pk,
        )
        return
    user.set_unusable_password()
    user.save(update_fields=["password"])


@router.post(
    "/sign-out-everywhere",
    auth=AuthBearer(),
    response={204: None},
    summary="Sign out of every browser, app and device",
    description=(
        "Every sign-in token issued until now stops working, including the "
        "one that made this call. Push notifications to every browser stop, "
        "AI apps connected to the account are disconnected and Django admin "
        "sessions end. Signing in "
        "again issues a new token."
    ),
)
def post_sign_out_everywhere(request):
    user = request.user
    _set_cutoff(user)
    UserSubscription.objects.filter(user=user).delete()
    revoke_all_for_user(user, "signed out everywhere")
    _end_django_sessions(user)
    return 204, None
