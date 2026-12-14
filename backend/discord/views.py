"""Views for the Discord app, deprecated"""

import logging

from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.http import HttpRequest
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from app.dev_switches import fake_login_user_id

from .client import DiscordClient, DiscordError, discord_authorize_url
from users.helpers import make_user_objects
from users.redirects import (
    default_login_redirect_url,
    safe_login_redirect_url,
)

discord = DiscordClient()

logger = logging.getLogger(__name__)
auth_url_discord = discord_authorize_url(
    settings.DISCORD_CLIENT_ID, settings.DISCORD_ADMIN_REDIRECT_URL
)


def discord_login(request: HttpRequest):  # pylint: disable=unused-argument
    """
    Backend login via Discord

    See `users.router.login()` for frontend (website) login API.

    Redirects the user to Discord; they will be redirected back which will
    be handled by `discord_login_redirect`.

    This backend login is used for...

    1) Admin page access
    2) Authentication during the ESI SSO process for getting/refreshing tokens
    """
    fake_user_id = fake_login_user_id()
    if fake_user_id:
        return fake_login(request, int(fake_user_id))

    # get next and store in session: only a page of this backend.
    logger.debug("Adding redirect URL to session: %s", request.GET.get("next"))
    request.session["next"] = _local_next(request, request.GET.get("next"))
    logger.info(
        "Redirecting to Discord for backend login %s", auth_url_discord
    )
    return redirect(auth_url_discord)


def _local_next(request: HttpRequest, next_url):
    """``next`` when it is a page of this host, else None (no open redirect
    after the admin login)."""
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return None


def discord_logout(request: HttpRequest):
    logout(request)
    return redirect("/")


def discord_login_redirect(request: HttpRequest):
    logger.debug(
        "[DISCORD VIEW] :: Recived discord callback with code: %s",
        request.GET.get("code"),
    )
    code = request.GET.get("code")
    try:
        user = discord.complete_oauth_login(
            code, settings.DISCORD_ADMIN_REDIRECT_URL
        )
    except DiscordError as e:
        logger.log(
            e.log_level,
            "Discord OAuth backend login failed (%s): %d %s",
            e.id,
            e.status_code,
            e.description,
        )
        return redirect_to_error_page(request, e.code, error_id=e.id)

    django_user = make_user_objects(user)

    login(request, django_user)

    # Checked again: a session may hold a value stored before the check.
    next_url = _local_next(request, request.session.get("next")) or "/admin"

    logger.info(
        "[DISCORD VIEW] :: backend logon successful for %s, next = %s",
        django_user.username,
        next_url,
    )

    return redirect(next_url)


def redirect_to_error_page(request, error_code, error_id=None):
    """Redirects to a frontend authentication error page"""
    redirect_url = safe_login_redirect_url(
        request.session.get("authentication_redirect_url"),
        default_login_redirect_url(),
    )

    redirect_url = redirect_url + "?error=" + error_code
    if error_id:
        redirect_url = redirect_url + "&id=" + error_id
    logger.info("Redirecting to error URL... %s", redirect_url)
    return redirect(redirect_url)


def fake_login(request: HttpRequest, user_id):
    logger.info("Fake login user ID %d", user_id)

    django_user = User.objects.get(id=user_id)
    django_user.is_superuser = True
    django_user.is_staff = True
    django_user.save()

    logger.info("Fake login as user %s", django_user.username)

    login(request, django_user)

    return redirect("/admin")
