from django.conf import settings
from django.db import models


class NotificationChannel(models.TextChoices):
    WEB = "web", "Web push"
    DISCORD = "discord", "Discord DM"
    EVE_MAIL = "eve_mail", "Eve mail"


class NotificationDeliveryStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"
    SKIPPED = "skipped", "Skipped"
    READ = "read", "Read"


class NotificationPreference(models.Model):
    """Per-user channel enablement for a notification type. Missing row = registry default."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preferences",
    )
    notification_type = models.CharField(max_length=128, db_index=True)
    channel = models.CharField(
        max_length=32, choices=NotificationChannel.choices
    )
    enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "notification_type", "channel"],
                name="uniq_notification_pref_user_type_channel",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "notification_type"]),
        ]

    def __str__(self):
        state = "on" if self.enabled else "off"
        return (
            f"{self.user_id}:{self.notification_type}:{self.channel}={state}"
        )


class NotificationTopicSubscription(models.Model):
    """
    Explicit opt-in to a broadcast notification type's audience.

    Independent of channel prefs: this gates whether the user is in the
    audience; channel prefs gate how they receive it.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_topic_subscriptions",
    )
    notification_type = models.CharField(max_length=128, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "notification_type"],
                name="uniq_notification_topic_user_type",
            ),
        ]

    def __str__(self):
        return f"{self.user_id}:{self.notification_type}"


class NotificationDelivery(models.Model):
    """Outbound delivery attempt for one user × type × channel."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_deliveries",
    )
    notification_type = models.CharField(max_length=128, db_index=True)
    channel = models.CharField(
        max_length=32, choices=NotificationChannel.choices
    )
    payload = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=NotificationDeliveryStatus.choices,
        default=NotificationDeliveryStatus.PENDING,
        db_index=True,
    )
    error = models.TextField(blank=True, default="")
    attempts = models.PositiveIntegerField(default=0)
    idempotency_key = models.CharField(
        max_length=255, blank=True, null=True, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    discord_channel_id = models.CharField(
        max_length=32, blank=True, default=""
    )
    discord_message_id = models.CharField(
        max_length=32, blank=True, default=""
    )

    class Meta:
        indexes = [
            models.Index(fields=["status", "channel"]),
            models.Index(
                fields=["idempotency_key", "channel"],
                name="notif_delivery_idem_channel",
            ),
        ]
        constraints = [
            # Unconditional: MySQL does not support partial unique indexes.
            # Multiple NULLs are allowed in MySQL unique indexes, so
            # deliveries without an idempotency_key store None (not "").
            models.UniqueConstraint(
                fields=["idempotency_key", "channel"],
                name="uniq_notif_delivery_idem_channel",
            ),
        ]

    def __str__(self):
        return (
            f"{self.notification_type}/{self.channel} → user {self.user_id} "
            f"[{self.status}]"
        )


class CharacterMailStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"


class CharacterMail(models.Model):
    """An EVE mail to a character nobody on the site owns
    (``notifications.eve_mail``). One row per ``key``: sending it again
    updates the row."""

    key = models.CharField(max_length=255, unique=True)
    character_id = models.BigIntegerField(db_index=True)
    notification_type = models.CharField(max_length=128)
    context = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=CharacterMailStatus.choices,
        default=CharacterMailStatus.PENDING,
    )
    # Why it didn't go out, as a page may show it.
    error = models.TextField(blank=True, default="")
    queued_at = models.DateTimeField()
    # When it last went out; kept while it is being sent again.
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.key} [{self.status}]"


class NotificationFeedback(models.Model):
    """A recipient's yes or no on one delivery.

    Types registered with ask_helpful ask "Was this helpful?"; types
    registered with ask_yes_no ask the message itself, with Yes and No
    buttons (`helpful` then holds the answer). Answering again updates the
    row.
    """

    delivery = models.OneToOneField(
        NotificationDelivery,
        on_delete=models.CASCADE,
        related_name="feedback",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_feedback",
    )
    # Copied from the delivery so answers filter by type without a join.
    notification_type = models.CharField(max_length=128, db_index=True)
    helpful = models.BooleanField()
    comment = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        answer = "yes" if self.helpful else "no"
        return f"{self.notification_type} → user {self.user_id}: {answer}"


class NotificationFormResponse(models.Model):
    """A recipient's written answers on one delivery that carries a form.

    Types registered with ask_form put their questions in the delivery's
    payload (`form`); `answers` holds one text per question, in that order,
    empty for a question they skipped. Answering again updates the row.
    """

    delivery = models.OneToOneField(
        NotificationDelivery,
        on_delete=models.CASCADE,
        related_name="form_response",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_form_responses",
    )
    answers = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"form on delivery {self.delivery_id} → user {self.user_id}"
