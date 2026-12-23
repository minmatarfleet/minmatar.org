from django.contrib.auth.models import User
from django.db import models


class CharacterStock(models.Model):
    """How much of one industry material a character has at one location.

    From the character's ESI assets, for our build locations only: the build
    planner counts what a pilot has where they build. Rewritten whenever the
    assets are read (`industry.helpers.own_stock`). Only its pilot sees it.
    """

    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="industry_stock",
        # The unique constraint's index leads with it.
        db_index=False,
    )
    # The station or structure, also for what lies in a container there.
    location_id = models.BigIntegerField()
    type_id = models.IntegerField()
    quantity = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "location_id", "type_id"],
                name="industry_character_stock_unique",
            )
        ]

    def __str__(self) -> str:
        return f"{self.quantity} of {self.type_id} at {self.location_id}"


class PastedStock(models.Model):
    """Stock a pilot pasted: counted at every location, instead of what ESI
    shows of their characters."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="pasted_stock"
    )
    # [{"type_id": 34, "name": "Tritanium", "quantity": 1000}, ...]
    lines = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Pasted stock of {self.user}"
