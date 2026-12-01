from django.contrib import admin

from notifications.models import (
    NotificationDelivery,
    NotificationFeedback,
    NotificationPreference,
    NotificationTopicSubscription,
)


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "notification_type",
        "channel",
        "enabled",
        "updated_at",
    )
    list_filter = ("channel", "enabled", "notification_type")
    search_fields = ("user__username", "notification_type")


@admin.register(NotificationTopicSubscription)
class NotificationTopicSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "notification_type", "created_at")
    search_fields = ("user__username", "notification_type")


@admin.register(NotificationDelivery)
class NotificationDeliveryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "notification_type",
        "channel",
        "status",
        "attempts",
        "created_at",
        "sent_at",
        "read_at",
    )
    list_filter = ("channel", "status", "notification_type")
    search_fields = (
        "user__username",
        "idempotency_key",
        "error",
        "discord_message_id",
    )
    readonly_fields = (
        "payload",
        "created_at",
        "updated_at",
        "sent_at",
        "read_at",
        "discord_channel_id",
        "discord_message_id",
    )


@admin.register(NotificationFeedback)
class NotificationFeedbackAdmin(admin.ModelAdmin):
    """Answers to Was this helpful? One row per delivery."""

    list_display = (
        "updated_at",
        "notification_type",
        "user",
        "helpful",
        "comment",
    )
    list_filter = ("notification_type", "helpful")
    search_fields = ("user__username", "comment")
    date_hierarchy = "updated_at"
    list_select_related = ("user",)
    readonly_fields = (
        "delivery",
        "user",
        "notification_type",
        "helpful",
        "comment",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False
