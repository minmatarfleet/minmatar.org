"""A battle report at /brs/<slug>: killmails from systems and times, a
zKillboard or br.evetools link, or a list of killmail ids, split into sides.

The killmails are snapshotted on the report (``killmails``, the snapshot
rows of ``fleets.helpers.fights.battle``) because the feed purges mails
after 30 days. ``sides`` holds the sides the creator set, or null for the
automatic split.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone
from django.utils.crypto import get_random_string

from app.models import MinmatarSoftDeleteModel

SLUG_LENGTH = 8
SLUG_CHARS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_slug() -> str:
    return get_random_string(SLUG_LENGTH, SLUG_CHARS)


class BattleReportStatus(models.TextChoices):
    PENDING = "pending", "Building"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"


class BattleReportVisibility(models.TextChoices):
    PUBLIC = "public", "Anyone with the link"
    MEMBERS = "members", "Alliance members"


class BattleReport(MinmatarSoftDeleteModel):
    slug = models.CharField(
        max_length=16, unique=True, default=new_slug, editable=False
    )
    title = models.CharField(max_length=120, blank=True)
    description = models.TextField(max_length=2000, blank=True)
    visibility = models.CharField(
        max_length=16,
        choices=BattleReportVisibility.choices,
        default=BattleReportVisibility.PUBLIC,
    )
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # {"fights": [{"systems": [id], "start": iso, "end": iso}],
    #  "killmail_ids": [id], "url": str}
    sources = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=BattleReportStatus.choices,
        default=BattleReportStatus.PENDING,
    )
    error = models.TextField(blank=True)
    # True when zKillboard stopped answering part way: the report shows
    # what it found and asks for a rebuild.
    incomplete = models.BooleanField(default=False)
    built_at = models.DateTimeField(null=True, blank=True)

    killmails = models.JSONField(default=list, blank=True)
    names = models.JSONField(default=dict, blank=True)
    # [{"name": str, "groups": [alliance or corporation id]}] or null.
    sides = models.JSONField(null=True, blank=True)

    # Denormalised for the list.
    killmail_count = models.PositiveIntegerField(default=0)
    isk_destroyed = models.BigIntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    system_ids = models.JSONField(default=list, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["created_by", "created_at"]),
        ]

    # The build task's ``expires``: a report still Building after this was
    # dropped or lost with its worker, so it reads as failed and can be
    # rebuilt.
    BUILD_EXPIRES = timedelta(hours=6)

    @property
    def stalled(self) -> bool:
        return (
            self.status == BattleReportStatus.PENDING
            and self.updated_at is not None
            and self.updated_at < timezone.now() - self.BUILD_EXPIRES
        )

    @property
    def shown_status(self) -> str:
        return BattleReportStatus.FAILED if self.stalled else self.status

    def __str__(self) -> str:
        return str(self.title or self.slug)
