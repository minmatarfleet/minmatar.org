"""Notification preferences and topic subscription API."""

from typing import Annotated, List

from ninja import Router, Schema
from pydantic import Field

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from notifications.ack import AckError, ack_delivery_for_requester
from notifications.feedback import MAX_COMMENT, save_feedback
from notifications.forms import (
    MAX_ANSWER,
    MAX_QUESTIONS,
    form_answers,
    owned_form,
    save_form,
)
from notifications.models import (
    NotificationChannel,
    NotificationPreference,
    NotificationTopicSubscription,
)
from notifications.registry import all_types, get_type
from notifications.service import effective_preferences

router = Router(tags=["Notifications"])


class ChannelPreferenceSchema(Schema):
    channel: str
    enabled: bool
    allowed: bool = True


class NotificationTypeSchema(Schema):
    key: str
    feature: str
    label: str
    description: str
    supports_topic_subscription: bool
    topic_subscribed: bool = False
    channels: List[ChannelPreferenceSchema]


class FeaturePreferencesSchema(Schema):
    feature: str
    types: List[NotificationTypeSchema]


class PreferenceUpdateItem(Schema):
    notification_type: str
    channel: str
    enabled: bool


class PreferenceUpdateRequest(Schema):
    preferences: List[PreferenceUpdateItem] = Field(default_factory=list)


@router.get(
    "/preferences",
    response={200: List[FeaturePreferencesSchema]},
    auth=AuthBearer(),
)
def get_preferences(request):
    prefs = effective_preferences(request.user)
    topic_keys = set(
        NotificationTopicSubscription.objects.filter(
            user=request.user
        ).values_list("notification_type", flat=True)
    )
    by_feature: dict[str, list] = {}
    for ntype in all_types():
        if ntype.needs_feature and not can_use_feature(
            request.user, ntype.needs_feature
        ):
            continue
        channel_prefs = []
        for channel in NotificationChannel.values:
            allowed = channel in ntype.allowed_channels()
            enabled = prefs.get(ntype.key, {}).get(
                channel, ntype.default_enabled(channel) if allowed else False
            )
            if not allowed:
                continue
            channel_prefs.append(
                ChannelPreferenceSchema(
                    channel=channel,
                    enabled=enabled,
                    allowed=True,
                )
            )
        by_feature.setdefault(ntype.feature, []).append(
            NotificationTypeSchema(
                key=ntype.key,
                feature=ntype.feature,
                label=ntype.label,
                description=ntype.description,
                supports_topic_subscription=ntype.supports_topic_subscription,
                topic_subscribed=ntype.key in topic_keys,
                channels=channel_prefs,
            )
        )
    return [
        FeaturePreferencesSchema(feature=feature, types=types)
        for feature, types in sorted(by_feature.items())
    ]


@router.put(
    "/preferences",
    response={200: List[FeaturePreferencesSchema], 400: ErrorResponse},
    auth=AuthBearer(),
)
def put_preferences(request, payload: PreferenceUpdateRequest):
    validated: list[tuple[str, str, bool]] = []
    for item in payload.preferences:
        try:
            ntype = get_type(item.notification_type)
        except KeyError:
            return 400, ErrorResponse(
                detail=f"Unknown notification type: {item.notification_type}"
            )
        if item.channel not in ntype.allowed_channels():
            return 400, ErrorResponse(
                detail=(
                    f"Channel {item.channel} not allowed for "
                    f"{item.notification_type}"
                )
            )
        validated.append((item.notification_type, item.channel, item.enabled))

    with transaction.atomic():
        for notification_type, channel, enabled in validated:
            NotificationPreference.objects.update_or_create(
                user=request.user,
                notification_type=notification_type,
                channel=channel,
                defaults={"enabled": enabled},
            )
    return get_preferences(request)


@router.post(
    "/topics/{type_key}",
    response={201: dict, 400: ErrorResponse},
    auth=AuthBearer(),
)
def subscribe_topic(request, type_key: str):
    try:
        ntype = get_type(type_key)
    except KeyError:
        return 400, ErrorResponse(detail=f"Unknown type: {type_key}")
    if not ntype.supports_topic_subscription:
        return 400, ErrorResponse(
            detail=f"Type {type_key} does not support topic subscription"
        )
    NotificationTopicSubscription.objects.get_or_create(
        user=request.user, notification_type=type_key
    )
    return 201, {"notification_type": type_key, "subscribed": True}


@router.delete(
    "/topics/{type_key}",
    response={204: None, 400: ErrorResponse},
    auth=AuthBearer(),
)
def unsubscribe_topic(request, type_key: str):
    try:
        get_type(type_key)
    except KeyError:
        return 400, ErrorResponse(detail=f"Unknown type: {type_key}")
    NotificationTopicSubscription.objects.filter(
        user=request.user, notification_type=type_key
    ).delete()
    return 204, None


class AckDeliveryRequest(Schema):
    discord_user_id: int


class AckDeliveryResponse(Schema):
    id: int
    status: str
    delete_message: bool = True


@router.post(
    "/deliveries/{delivery_id}/ack",
    response={
        200: AckDeliveryResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Mark a Discord notification delivery as read (bot / user)",
)
def ack_delivery(request, delivery_id: int, payload: AckDeliveryRequest):
    """
    Called by the Discord bot when the user clicks Mark as read.

    Owners may ack their own deliveries. Staff/superuser tokens (bot service)
    may ack on behalf of a Discord user after ownership checks.
    """
    try:
        delivery = ack_delivery_for_requester(
            delivery_id,
            requester=request.user,
            discord_user_id=payload.discord_user_id,
        )
    except AckError as exc:
        return exc.status_code, ErrorResponse(detail=str(exc))

    return 200, AckDeliveryResponse(
        id=delivery.id,
        status=delivery.status,
        delete_message=True,
    )


class DeliveryFeedbackRequest(Schema):
    discord_user_id: int
    helpful: bool
    comment: str = Field(default="", max_length=MAX_COMMENT)


class DeliveryFeedbackResponse(Schema):
    delivery_id: int
    helpful: bool
    comment: str
    # What the bot tells the pilot, instead of "saved".
    reply: str = ""


@router.post(
    "/deliveries/{delivery_id}/feedback",
    response={
        200: DeliveryFeedbackResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Answer Was this helpful? on a Discord notification (bot / user)",
)
def delivery_feedback(
    request, delivery_id: int, payload: DeliveryFeedbackRequest
):
    """
    Called by the Discord bot when the recipient sends the Was this helpful?
    form. Same ownership rules as Mark as read. Answering again replaces the
    earlier answer.
    """
    try:
        feedback, reply = save_feedback(
            delivery_id,
            requester=request.user,
            discord_user_id=payload.discord_user_id,
            helpful=payload.helpful,
            comment=payload.comment,
        )
    except AckError as exc:
        return exc.status_code, ErrorResponse(detail=str(exc))
    return 200, DeliveryFeedbackResponse(
        delivery_id=feedback.delivery_id,
        helpful=feedback.helpful,
        comment=feedback.comment,
        reply=reply,
    )


class DeliveryFormQuestion(Schema):
    label: str
    description: str
    answer: str


class DeliveryFormResponse(Schema):
    delivery_id: int
    title: str
    questions: List[DeliveryFormQuestion]


class DeliveryFormRequest(Schema):
    discord_user_id: int
    answers: List[Annotated[str, Field(max_length=MAX_ANSWER)]] = Field(
        max_length=MAX_QUESTIONS
    )


def _form_response(delivery) -> DeliveryFormResponse:
    return DeliveryFormResponse(
        delivery_id=delivery.id,
        title=delivery.payload.get("title") or "",
        questions=[
            DeliveryFormQuestion(**row) for row in form_answers(delivery)
        ],
    )


@router.get(
    "/deliveries/{delivery_id}/form",
    response={
        200: DeliveryFormResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="The form on a Discord notification (bot / user)",
)
def get_delivery_form(request, delivery_id: int, discord_user_id: int):
    """
    Called by the Discord bot when the recipient clicks Answer. Same
    ownership rules as Mark as read. Carries their saved answers, if any.
    """
    try:
        delivery = owned_form(
            delivery_id,
            requester=request.user,
            discord_user_id=discord_user_id,
        )
    except AckError as exc:
        return exc.status_code, ErrorResponse(detail=str(exc))
    return 200, _form_response(delivery)


@router.post(
    "/deliveries/{delivery_id}/form",
    response={
        200: DeliveryFormResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Answer the form on a Discord notification (bot / user)",
)
def post_delivery_form(
    request, delivery_id: int, payload: DeliveryFormRequest
):
    """
    One answer per question, in order; empty for a skipped one. Answering
    again replaces the earlier answers.
    """
    try:
        delivery = save_form(
            delivery_id,
            requester=request.user,
            discord_user_id=payload.discord_user_id,
            answers=payload.answers,
        )
    except AckError as exc:
        return exc.status_code, ErrorResponse(detail=str(exc))
    return 200, _form_response(delivery)
