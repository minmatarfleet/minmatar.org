"""The two line-ups a doctrine can have: Navy and Open.

Navy is what the navy gates of Faction Warfare let in, with tech 1 logistics.
Open has no gate to pass and brings tech 2 logistics instead. A doctrine has
them once someone turns on its Navy variant; most have one line-up. docs/fittings.md, "Navy and Open".
"""

from django.db import models


class DoctrineVariant(models.TextChoices):
    NAVY = "navy", "Navy"
    OPEN = "open", "Open"

    @property
    def note(self) -> str:
        """What sets it apart, for a ping and the in-game fleet message."""
        return VARIANT_NOTES[self]

    @property
    def said(self) -> str:
        return f"{self.label}, {self.note}"


VARIANT_NOTES = {
    DoctrineVariant.NAVY: "Tech 1 and navy only",
    DoctrineVariant.OPEN: "Tech 2 logi",
}
