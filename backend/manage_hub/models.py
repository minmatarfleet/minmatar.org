"""What pilots' assistants asked to change, and which actions must ask.

docs/architecture/assistant-actions.md has the rules.
"""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

EXPIRES_AFTER = timedelta(days=7)


def _expires_at():
    return timezone.now() + EXPIRES_AFTER


class AssistantRequestQuerySet(models.QuerySet):
    def waiting(self):
        return self.filter(
            state=AssistantRequest.State.WAITING,
            expires_at__gt=timezone.now(),
        )

    def overdue(self):
        return self.filter(
            state=AssistantRequest.State.WAITING,
            expires_at__lte=timezone.now(),
        )


class AssistantRequest(models.Model):
    """One ask, for the settings of one screen: its approver takes all of it,
    part of it, or none."""

    class State(models.TextChoices):
        WAITING = "waiting", "Waiting"
        APPROVED = "approved", "Approved"
        TURNED_DOWN = "turned_down", "Turned down"
        WITHDRAWN = "withdrawn", "Withdrawn"
        EXPIRED = "expired", "Expired"

    objects = AssistantRequestQuerySet.as_manager()

    asked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assistant_requests",
    )
    # The app the pilot asked through: "Claude".
    assistant = models.CharField(max_length=100)
    # A key of manage_hub.screens.
    screen = models.CharField(max_length=40)
    # The code of the tribe group whose chiefs decide; blank for superusers.
    approver_group = models.CharField(max_length=64, blank=True)
    state = models.CharField(
        max_length=16, choices=State.choices, default=State.WAITING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_expires_at)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(
                fields=["state", "expires_at"], name="assistant_req_waiting"
            ),
        ]

    def __str__(self):
        return f"{self.screen} request {self.pk} ({self.state})"

    @property
    def is_waiting(self) -> bool:
        return (
            self.state == self.State.WAITING
            and self.expires_at > timezone.now()
        )


class AssistantRequestChange(models.Model):
    """One value the request would change."""

    class Outcome(models.TextChoices):
        ASKED = "asked", "Asked"
        SAVED = "saved", "Saved"
        LEFT_OUT = "left_out", "Left out"

    request = models.ForeignKey(
        AssistantRequest, on_delete=models.CASCADE, related_name="changes"
    )
    # A key of manage_hub.assistant_actions.ACTIONS.
    action = models.CharField(max_length=64)
    target_id = models.BigIntegerField()
    # What the page calls it: "Jita → Rens".
    title = models.CharField(max_length=255)
    field = models.CharField(max_length=64)
    # The value when it was asked, and the one asked for.
    old = models.JSONField(null=True)
    new = models.JSONField(null=True)
    # What the assistant gave for it: "reason", "answers", "evidence",
    # "effect" and "warning" (agent_access/setting_tools.py). Null: a row the
    # release before wrote during a deploy.
    why = models.JSONField(default=dict, blank=True, null=True)
    outcome = models.CharField(
        max_length=16, choices=Outcome.choices, default=Outcome.ASKED
    )

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.title}: {self.old} -> {self.new}"


class AssistantActionMode(models.Model):
    """What a superuser chose for one action. No row: its starting mode."""

    action = models.CharField(max_length=64, unique=True)
    needs_approval = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return str(self.action)
