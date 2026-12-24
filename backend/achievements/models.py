from django.contrib.auth.models import User
from django.db import models


class DeploymentTotals(models.Model):
    """What a deployment came to, for "40 of 100 fleets". A snapshot: every
    refresh rewrites it (achievements.helpers.refresh)."""

    deployment = models.CharField(max_length=64, unique=True)
    fleets = models.PositiveIntegerField(default=0)
    pilots = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Deployment totals"

    def __str__(self) -> str:
        return f"{self.deployment}: {self.pilots} pilots"


class PilotDeployment(models.Model):
    """One pilot's part in a deployment. A snapshot, like the totals."""

    deployment = models.CharField(max_length=64)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="deployments_flown"
    )
    days = models.PositiveIntegerField()
    fleets = models.PositiveIntegerField(default=0)
    kills = models.PositiveIntegerField(default=0)
    rank = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["deployment", "user"],
                name="achievement_deployment_user_unique",
            )
        ]
        indexes = [models.Index(fields=["deployment", "rank"])]

    def __str__(self) -> str:
        return f"{self.user} {self.deployment} #{self.rank}"


class PilotRoleCount(models.Model):
    """Fleets a pilot flew in one role, or led. A snapshot."""

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="fleet_role_counts"
    )
    role = models.CharField(max_length=32)
    fleets = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role"], name="achievement_user_role_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} {self.role} {self.fleets}"


class WeeklyTop(models.Model):
    """The alliance's best pilot of a week. Decided once and kept."""

    code = models.CharField(max_length=32)
    week_start = models.DateField()
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="weekly_tops"
    )
    value = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-week_start", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["code", "week_start"],
                name="achievement_weekly_top_unique",
            )
        ]

    def __str__(self) -> str:
        return f"{self.week_start} {self.code}: {self.user}"
