from django.contrib import admin

from notifications.forms import form_answers
from notifications.models import (
    CharacterMail,
    NotificationDelivery,
    NotificationFeedback,
    NotificationFormResponse,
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


@admin.register(NotificationFormResponse)
class NotificationFormResponseAdmin(admin.ModelAdmin):
    """Answers to forms sent by DM. One row per delivery."""

    list_display = ("updated_at", "user", "form_title")
    search_fields = ("user__username",)
    date_hierarchy = "updated_at"
    list_select_related = ("user", "delivery")
    fields = readonly_fields = (
        "delivery",
        "user",
        "questions_and_answers",
        "created_at",
        "updated_at",
    )

    @admin.display(description="Form")
    def form_title(self, response):
        return response.delivery.payload.get("title") or "-"

    @admin.display(description="Answers")
    def questions_and_answers(self, response):
        return "\n\n".join(
            f"{row['label']}\n{row['answer'] or '(skipped)'}"
            for row in form_answers(response.delivery)
        )

    def has_add_permission(self, request):
        return False


@admin.register(CharacterMail)
class CharacterMailAdmin(admin.ModelAdmin):
    list_display = ("key", "character_id", "status", "error", "sent_at")
    list_filter = ("status", "notification_type")
    search_fields = ("key", "character_id")
    readonly_fields = [f.name for f in CharacterMail._meta.fields]
