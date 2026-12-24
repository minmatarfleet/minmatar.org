"""What the jump planner stores: who may be asked for a cyno, what was asked,
and who waits for a system to open (docs/universe/jump-planner.md)."""

from django.conf import settings
from django.db import models


class CynoPilot(models.Model):
    """A character whose pilot is willing to light cynos for others. No row:
    they are never asked or counted."""

    character = models.OneToOneField(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="cyno_pilot",
    )
    # Who said so: a character that moved to someone else isn't asked.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cyno_pilots",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.character} lights cynos"


class CynoAsk(models.Model):
    """One capital pilot asking for the cynos of one move."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cyno_asks",
    )
    # Empty for a ship the pilot only tried on.
    character_id = models.BigIntegerField(null=True, blank=True)
    # Who the messages say is asking.
    pilot_name = models.CharField(max_length=255)
    ship_type_id = models.BigIntegerField()
    ship_name = models.CharField(max_length=255)
    # The planner's address, to open the route again.
    query = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    # After the last cyno: the ask is over by itself.
    ends_at = models.DateTimeField()
    taken_back_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "created_at"])]

    def __str__(self):
        return f"{self.pilot_name}: {self.ship_name}"


class CynoAskStop(models.Model):
    """A system the ask needs a cyno in, and when."""

    ask = models.ForeignKey(
        CynoAsk, on_delete=models.CASCADE, related_name="stops"
    )
    system_id = models.BigIntegerField()
    system_name = models.CharField(max_length=100)
    at = models.DateTimeField()

    class Meta:
        ordering = ["at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["ask", "system_id"], name="uniq_cyno_ask_stop"
            )
        ]

    def __str__(self):
        return f"{self.system_name} at {self.at:%H:%M}"


class CynoAskPilot(models.Model):
    """One pilot asked for one stop, with the ship they have there."""

    stop = models.ForeignKey(
        CynoAskStop, on_delete=models.CASCADE, related_name="asked"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="asked_for_cynos",
    )
    character_id = models.BigIntegerField()
    character_name = models.CharField(max_length=255)
    ship_name = models.CharField(max_length=255)
    # Null until they answer.
    says_yes = models.BooleanField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    # Said yes after someone else did: asked again if that one drops out.
    spare = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["stop", "user"], name="uniq_cyno_ask_pilot"
            )
        ]

    def __str__(self):
        return f"{self.character_name}: {self.stop}"


class UndockWatch(models.Model):
    """A capital stuck in a station of an Amarr-held system. Its pilot gets
    one message when it can undock, and the row goes."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="undock_watches",
    )
    character_id = models.BigIntegerField()
    ship_type_id = models.BigIntegerField()
    ship_name = models.CharField(max_length=255)
    system_id = models.BigIntegerField()
    system_name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "character_id", "ship_type_id", "system_id"],
                name="uniq_undock_watch",
            )
        ]

    def __str__(self):
        return f"{self.ship_name} in {self.system_name}"
