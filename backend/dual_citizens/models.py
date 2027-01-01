from django.contrib.auth.models import User
from django.db import models

from eveonline.models import EveCharacter


class DualCitizenFlag(models.Model):
    """The pilot also flies in another group, and their account page asks for
    the character they fly there (docs/dual-citizens.md).

    On while ``ended_at`` is null, and at most one is on for each pilot:
    ``helpers.flag_pilot`` locks the user's row, because MySQL has no
    conditional unique constraint. Ended rows stay as the pilot's history.
    """

    REASON_MAX_LENGTH = 500

    class Source(models.TextChoices):
        APPLICATION = "application", "Said yes on their application"
        LEADER = "leader", "Flagged by a leader or recruiter"

    class Ending(models.TextChoices):
        REMOVED = "removed", "Removed by a leader"
        JOINED = "joined", "The linked character joined us"

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="dual_citizen_flags"
    )
    source = models.CharField(max_length=16, choices=Source.choices)
    # Leaders and recruiters only: never in the pilot's own API view.
    reason = models.CharField(
        max_length=REASON_MAX_LENGTH, blank=True, default=""
    )
    flagged_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # The assistant the leader did it with, such as "Claude".
    assistant = models.CharField(max_length=100, blank=True, default="")
    flagged_at = models.DateTimeField(auto_now_add=True)

    # Counts only while the pilot still owns it: read ``linked_character``.
    character = models.ForeignKey(
        EveCharacter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dual_citizen_flags",
    )
    linked_at = models.DateTimeField(null=True, blank=True)

    # "I'm not a dual citizen", in the pilot's own words.
    answer = models.CharField(
        max_length=REASON_MAX_LENGTH, blank=True, default=""
    )
    answered_at = models.DateTimeField(null=True, blank=True)

    ended_at = models.DateTimeField(null=True, blank=True)
    ended_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    ending = models.CharField(
        max_length=16, choices=Ending.choices, blank=True, default=""
    )

    class Meta:
        indexes = [models.Index(fields=["user", "ended_at"])]

    def __str__(self):
        return f"{self.user} dual citizen, {self.ending or 'on'}"

    @property
    def linked_character(self) -> EveCharacter | None:
        """The pilot's dual citizen character. A character that moved to
        another account, or left this one, has to be linked again."""
        character = self.character
        if character is None or character.user_id != self.user_id:
            return None
        return character

    @property
    def open_answer(self) -> str:
        """ "I'm not a dual citizen", until they link a character after all.
        A character we linked for them comes before it, and doesn't count."""
        if self.answered_at is None:
            return ""
        if (
            self.linked_character
            and self.linked_at
            and self.linked_at > self.answered_at
        ):
            return ""
        return self.answer
