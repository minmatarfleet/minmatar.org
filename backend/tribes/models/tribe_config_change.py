from django.db import models


class TribeConfigChange(models.Model):
    """One change to a tribe or group's configuration: who, what, when,
    and the values before and after. Rows are only ever added."""

    user = models.ForeignKey(
        "auth.User",
        null=True,
        on_delete=models.SET_NULL,
        related_name="tribe_config_changes",
    )
    # Kept as text so the row still reads after the pilot is deleted.
    user_name = models.CharField(max_length=150, blank=True, default="")
    tribe = models.ForeignKey(
        "tribes.Tribe",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="config_changes",
    )
    tribe_group = models.ForeignKey(
        "tribes.TribeGroup",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="config_changes",
    )
    # A short key such as "rules", "grant", "lock" or "about".
    action = models.CharField(max_length=40, db_index=True)
    summary = models.CharField(max_length=255)
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"{self.action}: {self.summary}"

    class Meta:
        ordering = ["-created_at", "-id"]
