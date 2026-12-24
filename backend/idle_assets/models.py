from django.conf import settings
from django.db import models


class PrivateAssets(models.Model):
    """A pilot who keeps their assets to themselves: a row means private.

    Organizers, directors and haulers then see nothing of theirs, and no
    total counts it. Superusers still can.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="private_assets",
    )
    since = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "private assets"

    def __str__(self):
        return f"{self.user} keeps their assets private"
