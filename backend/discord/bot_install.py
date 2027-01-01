"""Sending someone to Discord to add the bot or change its role, and back.

The corporation, campaign and tribe flows share this. Each keeps its own
session key and callback; the callback checks Discord's state against the
session, so it only links a server for the browser that started it.
"""

from __future__ import annotations

import secrets

from django.shortcuts import redirect

from discord import bot_permissions
from discord.models import DiscordGuild


def start(
    request,
    session_key: str,
    pending: dict,
    *,
    redirect_uri: str,
    permissions: int,
    guild_id: int | None = None,
):
    """Remember the install in the session and go to Discord's page."""
    state = secrets.token_urlsafe(24)
    request.session[session_key] = {
        **pending,
        "state": state,
        "permissions": permissions,
        "guild_id": str(guild_id or ""),
    }
    request.session.modified = True
    return redirect(
        bot_permissions.authorize_url(
            state=state,
            redirect_uri=redirect_uri,
            permissions=permissions,
            guild_id=guild_id,
        )
    )


def refusal(pending, owner, code, state, error, guild_id) -> str | None:
    """Why Discord's answer can't be used, before anything about the server:
    the person said no, the sign-in is stale, something is missing, or it is
    for another server than the one being changed."""
    if error:
        return "denied" if error == "access_denied" else "oauth_error"
    if not pending.get("state") or state != pending["state"]:
        return "session_expired"
    asked_for = pending.get("guild_id")
    if asked_for and str(guild_id or "") != asked_for:
        return "oauth_error"
    if not code or owner is None:
        return "oauth_error"
    return None


def ask_for_more(
    request,
    session_key: str,
    pending: dict,
    *,
    redirect_uri: str,
    guild_id,
    kind: str,
    owner_pk: int,
):
    """A redirect back to Discord when the server they picked already uses
    the bot for something this link left out, else None. Once only."""
    if pending.get("again"):
        return None
    requested = int(pending.get("permissions") or 0)
    wider = bot_permissions.wider_bits(guild_id, requested, kind, owner_pk)
    if wider is None:
        return None
    return start(
        request,
        session_key,
        {**pending, "again": True},
        redirect_uri=redirect_uri,
        permissions=wider,
        guild_id=int(guild_id),
    )


def read_back(guild_id) -> None:
    """Read the role Discord just set, before the page says what it is."""
    guild = DiscordGuild.objects.filter(guild_id=int(guild_id)).first()
    if guild is None:
        return
    if bot_permissions.refresh(guild, force=True) is None:
        # What was stored is from before the change. Unknown stops nothing
        # the site does, and the next read fills it in.
        bot_permissions.store_bot_permissions(guild, None)
