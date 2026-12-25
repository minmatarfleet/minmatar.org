from django.db import models


class TribeGroupGoal(models.Model):
    """A group's target for one calendar month: what the site proposed and
    what a chief confirmed. Only the Mining group sets one, in m³."""

    tribe_group = models.ForeignKey(
        "tribes.TribeGroup",
        on_delete=models.CASCADE,
        related_name="goals",
    )
    month = models.DateField(help_text="The first day of the month.")
    proposed_m3 = models.BigIntegerField(null=True, blank=True)
    reasoning = models.CharField(max_length=500, blank=True, default="")
    proposed_at = models.DateTimeField(null=True, blank=True)
    goal_m3 = models.BigIntegerField(null=True, blank=True)
    confirmed_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.tribe_group} {self.month:%Y-%m}"

    class Meta:
        ordering = ["-month"]
        constraints = [
            models.UniqueConstraint(
                fields=["tribe_group", "month"],
                name="tribes_tribegroupgoal_unique_per_month",
            )
        ]
