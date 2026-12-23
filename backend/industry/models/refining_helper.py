from django.contrib.auth.models import User
from django.db import models


class RefiningHelper(models.Model):
    """A character its pilot offers to refine other members' ore with.

    A row is the switch being on: it shows the character's name and yield to
    members in the build planner. ``user`` is who switched it on, so a
    character that moves to another account stops being offered.
    """

    character = models.OneToOneField(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="refining_helper",
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="refining_helpers"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.character} refines for others"
