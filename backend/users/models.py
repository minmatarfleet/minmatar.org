from django.contrib.auth.models import User
from django.db import models


class UserDesktopSettings(models.Model):
    """Minmatar Fleet desktop app settings (window positions, toggles).

    Stored on the account so they follow the pilot to any PC and the app
    keeps nothing on disk but its session token. The app owns the keys;
    the API only checks size and shape.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="desktop_settings",
    )
    values = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "User desktop settings"
        verbose_name_plural = "User desktop settings"

    def __str__(self):
        return f"{self.user.username} · desktop settings"


class UserSignOut(models.Model):
    """ "Sign out everywhere": sign-in tokens issued at or before
    ``tokens_valid_after`` stop working (authentication.AuthBearer).

    Tokens carry their issue time (``iat``), so this reaches every token
    already handed out, on any device, without changing the clients.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="sign_out",
    )
    tokens_valid_after = models.DateTimeField()

    class Meta:
        verbose_name = "User sign-out"
        verbose_name_plural = "User sign-outs"

    def __str__(self):
        return f"{self.user.username} · signed out everywhere"


class ServiceAccount(User):
    """Holds the permission that marks the Discord bot's API user.

    A proxy with no table: it only gives ``users.service_account`` a home.
    The permission is granted to one user directly (not through an
    auth.Group, which would create and sync a Discord role). Grant it with
    ``manage.py service_account --grant <user_id>``.
    """

    class Meta:
        proxy = True
        default_permissions = ()
        permissions = [
            ("service_account", "Can call bot-only API endpoints"),
        ]
