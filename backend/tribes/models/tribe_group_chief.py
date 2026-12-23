from django.db import models


class TribeGroupChief(models.Model):
    """
    One of a tribe group's chiefs. A group can have any number.

    Every chief can manage the group and is pinged when it needs a chief.
    Pages show each chief's own timezones (timezones.PilotTimezone).
    ``TribeGroup.chief_target`` is how many the group wants. A group with
    none is led by its tribe chief as interim chief
    (docs/tribes/interim-chiefs.md).
    """

    tribe_group = models.ForeignKey(
        "tribes.TribeGroup",
        on_delete=models.CASCADE,
        related_name="chief_seats",
    )
    # Unused: groups had one seat per timezone until migration 0066. Kept so
    # the release before it can run during the deploy; drop it later.
    region = models.CharField(
        max_length=2, blank=True, default="", db_default="", editable=False
    )
    user = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        related_name="tribe_group_chief_seats",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.tribe_group}: {self.user}"

    class Meta:
        # Longest seated first.
        ordering = ["tribe_group_id", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["tribe_group", "user"],
                name="tribes_group_chief_one_seat_per_pilot",
            ),
        ]
