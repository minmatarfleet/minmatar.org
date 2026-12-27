from django.db import models

from django.contrib.auth.models import User
from eveonline.models import EveCharacter


class AuditEntry(models.Model):
    """An auditable event"""

    category_choices = (
        ("user_registered", "User registered"),
        ("user_deleted", "User deleteed"),
        ("primary_char", "Primary character set"),
        ("character_added", "Character added"),
        ("character_deleted", "Character deleted"),
        ("character_moved", "Character moved to another account"),
        ("team_change", "Team changed"),
        ("other", "Other"),
    )
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    character = models.ForeignKey(
        EveCharacter, on_delete=models.SET_NULL, null=True
    )
    old_character_id = models.BigIntegerField(null=True, blank=True)

    category = models.CharField(
        max_length=32, choices=category_choices, null=False, db_index=True
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    summary = models.CharField(max_length=255)

    # A setting saved on the site also says which one, what it was and what it
    # became, so Admin can list it and take it back (manage_hub/changes.py).
    # Everything below is empty on any other entry.
    class Action(models.TextChoices):
        CHANGED = "changed", "Changed"
        ADDED = "added", "Added"
        REMOVED = "removed", "Removed"

    # A key of manage_hub.screens, or one of manage_hub.changes' own.
    screen = models.CharField(
        max_length=40, blank=True, default="", db_default=""
    )
    title = models.CharField(
        max_length=255, blank=True, default="", db_default=""
    )
    action = models.CharField(
        max_length=16,
        choices=Action.choices,
        blank=True,
        default="",
        db_default="",
    )
    # Not foreign keys: the row outlives what it is about.
    target_type = models.CharField(
        max_length=64, blank=True, default="", db_default=""
    )
    target_id = models.BigIntegerField(null=True, blank=True)
    corporation_id = models.BigIntegerField(null=True, blank=True)
    tribe_group_id = models.BigIntegerField(null=True, blank=True)
    # [{field, label, old, new, old_text, new_text}]
    changes = models.JSONField(null=True, blank=True)
    # Done with a pilot's assistant: which one, and who asked when somebody
    # else approved it. ``user`` is whose sign-in saved it.
    assistant = models.CharField(
        max_length=100, blank=True, default="", db_default=""
    )
    asked_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # What the assistant did right away, as manage_hub.assistant_safety counts
    # it. Blank when a person approved it.
    assistant_action = models.CharField(
        max_length=64, blank=True, default="", db_default=""
    )
    undoes = models.OneToOneField(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="undone_by",
    )

    class Meta:
        indexes = [
            models.Index(fields=["screen", "-id"], name="audit_screen_id"),
        ]
