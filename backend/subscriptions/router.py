import logging
from typing import List

from ninja import Router
from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthBearer

from .models import UserSubscription
from .validation import MAX_SUBSCRIPTIONS_PER_USER, parse_subscription

router = Router(tags=["Subscriptions"])

log = logging.getLogger(__name__)


class Subscription(BaseModel):
    id: int = None
    user_id: int = None
    subscription: str


def map_sub(sub: UserSubscription) -> Subscription:
    return Subscription(
        id=sub.id,
        user_id=sub.user.id,
        subscription=sub.subscription,
    )


@router.get(
    "/",
    response={200: List[Subscription], 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    description="Returns subscriptions for the authenticated user. Pass user_id only if you are a superuser.",
)
def get_subscriptions(request, user_id: int = None):
    if user_id is not None and user_id != request.user.id:
        if not request.user.is_superuser:
            return 403, ErrorResponse(
                detail="You can only view your own subscriptions."
            )
    target_id = (
        user_id
        if (user_id is not None and request.user.is_superuser)
        else request.user.id
    )
    query = UserSubscription.objects.filter(user__id=target_id)
    response = [map_sub(sub) for sub in query]
    return response


@router.post(
    "/",
    response={
        201: Subscription,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    description="Creates a record of a user subscription. The subscription "
    "is a browser push subscription: an https endpoint on the browser "
    "vendor's push service, with its keys.",
)
def create_user_subscription(request, subscription: Subscription):
    if parse_subscription(subscription.subscription) is None:
        return 400, ErrorResponse(detail="Not a push subscription.")
    existing = UserSubscription.objects.filter(user=request.user)
    if existing.count() >= MAX_SUBSCRIPTIONS_PER_USER:
        # The oldest go: a browser that re-subscribes replaces its record.
        for old in existing.order_by("id")[
            : existing.count() - MAX_SUBSCRIPTIONS_PER_USER + 1
        ]:
            old.delete()
    sub = UserSubscription.objects.create(
        user=request.user,
        subscription=subscription.subscription,
    )
    return 201, map_sub(sub)


@router.delete(
    "/{sub_id}",
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    description="Deletes one of the authenticated user's subscription records.",
)
def delete_user_subscription(request, sub_id: int):
    sub = UserSubscription.objects.filter(id=sub_id).first()
    if not sub:
        return 404, ErrorResponse(detail=f"Subscription {sub_id} not found")
    if sub.user != request.user:
        return 403, ErrorResponse(
            detail="Not permitted to delete this subscription"
        )
    sub.delete()
    return 204, None
