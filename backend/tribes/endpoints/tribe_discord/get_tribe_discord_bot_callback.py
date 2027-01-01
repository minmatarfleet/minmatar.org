"""GET /discord/bot/callback - Discord sends a tribe chief back.

A missing guild id, the alliance Discord, a Fishermen server, or a server
another corporation or tribe already uses is refused before the code is
exchanged. Exchanging the code adds the bot and can reset its managed role.
"""

import logging
from typing import Optional

from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone
from ninja import Router
from requests import RequestException

from app.errors import create_error_id
from app.links import site_url
from discord import bot_install, bot_permissions
from discord.client import DiscordClient, DiscordError
from discord.guild_roles import (
    MappingError,
    install_block_reason,
    link_tribe_guild,
    queue_snapshot,
)
from discord.models import DiscordGuild
from eveonline.tasks.corporations import release_corporation_discord_guild
from tribes.endpoints.tribe_discord.access import (
    can_manage_tribe_discord,
    load_tribe,
)
from tribes.endpoints.tribe_discord.get_tribe_discord_bot_connect import (
    SESSION_KEY,
)
from tribes.helpers.structure import can_manage_structure
from tribes.models import TribeGroup
from users.redirects import oauth_redirect

logger = logging.getLogger(__name__)

PATH = "/discord/bot/callback"
METHOD = "get"
ROUTE_SPEC = {
    "response": {302: None},
    "include_in_schema": False,
    "summary": "Discord bot install callback for a tribe",
}

router = Router(tags=["Tribes"])


def _tribe_url(tribe) -> str:
    if tribe is None:
        return site_url("/alliance/tribes/")
    return site_url(f"/alliance/tribes/{tribe.pk}/")


def _with_params(url: str, params: str) -> str:
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{params}"


def _group_block_reason(group: TribeGroup, guild_id) -> str | None:
    """Why the bot's role on this server isn't this group's to set."""
    if not str(guild_id or "").isdigit() or not int(guild_id):
        return "missing_guild"
    parsed = int(guild_id)
    if bot_permissions.is_main_server(parsed):
        return "alliance_server"
    guild = DiscordGuild.objects.filter(guild_id=parsed).first()
    if guild is None:
        return None
    if (
        guild.corporations.exists()
        or guild.tribes.exists()
        or guild.tribe_group_bindings.exclude(tribe_group=group).exists()
    ):
        return "guild_taken"
    return None


def _group_callback(request, pending, code, state, error, guild_id):
    """The bot was added to a group's second server. The group's settings
    page then picks the member role there, which is what binds it."""
    group = (
        TribeGroup.objects.filter(pk=pending["group_id"])
        .select_related("tribe")
        .first()
    )
    return_url = (
        site_url(f"/alliance/tribes/{group.tribe_id}/{group.pk}/")
        if group
        else site_url("/alliance/tribes/")
    )

    def done(params: str):
        return oauth_redirect(
            f"{return_url}?section=external_guild&{params}#settings"
        )

    def fail(reason: str):
        logger.info("Group Discord bot link failed: %s", reason)
        return done(f"discord_bot_error={reason}")

    refused = bot_install.refusal(pending, group, code, state, error, guild_id)
    if refused:
        return fail(refused)
    user = User.objects.filter(id=pending.get("user_id")).first()
    if user is None or not can_manage_structure(user):
        return fail("not_allowed")
    blocked = _group_block_reason(group, guild_id)
    if blocked:
        return fail(blocked)
    again = bot_install.ask_for_more(
        request,
        SESSION_KEY,
        pending,
        redirect_uri=settings.DISCORD_TRIBE_BOT_REDIRECT_URL,
        guild_id=guild_id,
        kind=bot_permissions.TRIBE_GROUP,
        owner_pk=group.pk,
    )
    if again is not None:
        return again
    try:
        guild = DiscordClient().exchange_bot_code(
            code, settings.DISCORD_TRIBE_BOT_REDIRECT_URL
        )
    except (DiscordError, RequestException) as exc:
        logger.warning("Group Discord bot code exchange failed: %s", exc)
        return fail("exchange_failed")
    if bot_permissions.is_main_server(int(guild["id"])):
        logger.error(
            "Group %s added the bot to our main server; check the bot's role "
            "there",
            group.pk,
        )
        return fail("alliance_server")
    DiscordGuild.objects.update_or_create(
        guild_id=int(guild["id"]),
        defaults={
            "name": str(guild.get("name") or "")[:255] or str(guild["id"]),
            "is_active": True,
            "last_seen_at": timezone.now(),
        },
    )
    bot_install.read_back(guild["id"])
    logger.info("Group %s: bot on Discord guild %s", group.pk, guild["id"])
    return done("discord_bot=connected")


def get_tribe_discord_bot_callback(
    request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    guild_id: Optional[str] = None,
):
    pending = request.session.pop(SESSION_KEY, None) or {}
    request.session.modified = True
    if pending.get("group_id"):
        return _group_callback(request, pending, code, state, error, guild_id)
    tribe = (
        load_tribe(int(pending["tribe_id"]))
        if pending.get("tribe_id")
        else None
    )
    return_url = _tribe_url(tribe)

    def fail(reason: str):
        error_id = create_error_id()
        logger.info("Tribe Discord bot link failed: %s (%s)", reason, error_id)
        return oauth_redirect(
            _with_params(return_url, f"discord_bot_error={reason}")
        )

    refused = bot_install.refusal(pending, tribe, code, state, error, guild_id)
    if refused:
        return fail(refused)
    user = User.objects.filter(id=pending.get("user_id")).first()
    if user is None or not can_manage_tribe_discord(user, tribe):
        return fail("not_allowed")
    blocked = install_block_reason(guild_id, tribe_id=tribe.pk)
    if blocked:
        logger.warning(
            "Tribe %s tried to link Discord guild %s (%s)",
            tribe.pk,
            guild_id,
            blocked,
        )
        return fail(blocked)
    again = bot_install.ask_for_more(
        request,
        SESSION_KEY,
        pending,
        redirect_uri=settings.DISCORD_TRIBE_BOT_REDIRECT_URL,
        guild_id=guild_id,
        kind=bot_permissions.TRIBE,
        owner_pk=tribe.pk,
    )
    if again is not None:
        return again

    try:
        guild = DiscordClient().exchange_bot_code(
            code, settings.DISCORD_TRIBE_BOT_REDIRECT_URL
        )
    except (DiscordError, RequestException) as exc:
        logger.warning("Tribe Discord bot code exchange failed: %s", exc)
        return fail("exchange_failed")

    try:
        previous_id = link_tribe_guild(tribe, guild)
    except MappingError as exc:
        if exc.code == "alliance_server":
            logger.error(
                "Tribe %s added the bot to shared Discord guild %s; check "
                "the bot's role there",
                tribe.pk,
                guild.get("id"),
            )
        return fail(exc.code)

    bot_install.read_back(guild["id"])
    queue_snapshot(tribe.discord_guild_id)
    if previous_id is not None:
        release_corporation_discord_guild.delay(previous_id, "")
    logger.info("Tribe %s linked Discord guild %s", tribe.pk, guild.get("id"))
    return oauth_redirect(_with_params(return_url, "discord_bot=connected"))


router.get(PATH, **ROUTE_SPEC)(get_tribe_discord_bot_callback)
