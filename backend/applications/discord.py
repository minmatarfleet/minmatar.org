"""Discord helpers for corporation applications."""

import logging

from django.conf import settings

from app.links import site_url
from discord.client import DiscordClient, mention_only_roles
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.corporations.discord_bot import bot_invite_url
from eveonline.helpers.corporations.discord_invite import public_invite_url
from eveonline.helpers.corporations.slugs import corporation_slug
from eveonline.models import EveCorporation
from groups.models import EveCorporationGroup

from .l3arn import application_discord_description
from .requirements.services import apply_blockers

logger = logging.getLogger(__name__)
discord = DiscordClient()

APPLICATION_CHANNEL_ID = settings.DISCORD_APPLICATION_CHANNEL_ID


def recruiter_corporation_group(corporation):
    """Return the 'recruiter' EveCorporationGroup for this corporation, if any."""
    return EveCorporationGroup.objects.filter(
        corporation=corporation,
        group_type=EveCorporationGroup.GROUP_TYPE_RECRUITER,
    ).first()


def recruiter_role_id(corporation) -> int | None:
    """The Discord role id of the corporation's recruiters, if linked."""
    if not corporation:
        return None
    group = recruiter_corporation_group(corporation)
    if not group:
        return None
    try:
        discord_group = group.group.discord_group
    except Exception:  # expected: group has no linked Discord role
        return None
    if not discord_group or not discord_group.role_id:
        return None
    return discord_group.role_id


def _recruiter_role_mention(corporation) -> str:
    role_id = recruiter_role_id(corporation)
    return f"<@&{role_id}>" if role_id else ""


def application_url(application) -> str:
    return site_url(
        "/alliance/corporations/application/"
        f"{application.corporation_id}/{application.id}"
    )


def application_thread_title(application, corporation=None) -> str:
    primary_character = user_primary_character(application.user)
    if corporation is None:
        corporation = EveCorporation.objects.filter(
            corporation_id=application.corporation_id
        ).first()
    corp_name = (
        corporation.name if corporation else str(application.corporation_id)
    )
    character_name = (
        primary_character.character_name
        if primary_character
        else application.user.username
    )
    return f"{character_name} - {corp_name}"


def application_starter_message(application, corporation=None) -> str:
    user = application.user
    primary_character = user_primary_character(user)
    if corporation is None:
        corporation = EveCorporation.objects.filter(
            corporation_id=application.corporation_id
        ).first()
    corp_name = (
        corporation.name if corporation else str(application.corporation_id)
    )
    character_name = (
        primary_character.character_name
        if primary_character
        else user.username
    )

    message = f"<@{user.discord_user.id}>"
    message += _recruiter_role_mention(corporation)
    message += "\n\n"
    message += f"Main Character: {character_name}\n"
    message += f"Applying to: {corp_name}\n"
    blockers = apply_blockers(corporation, user.id) if corporation else []
    if blockers:
        # Short: the description's length budget leaves ~300 characters.
        message += (
            f":warning: Applied without meeting {len(blockers)} required "
            "rule(s); skills are being refreshed, see the application page.\n"
        )
    description = application_discord_description(application.description)
    message += f"Description: {description}\n"
    message += f"{application_url(application)}\n"
    return message


def application_starter_mentions(application, corporation=None) -> dict:
    """Who the starter post pings: the applicant and the recruiters, only.

    The applicant writes the description in the post, so a mention typed
    into it (@everyone, a role, another member) must not ping anyone.
    """
    if corporation is None:
        corporation = EveCorporation.objects.filter(
            corporation_id=application.corporation_id
        ).first()
    role_id = recruiter_role_id(corporation)
    return {
        "parse": [],
        "users": [str(application.user.discord_user.id)],
        "roles": [str(role_id)] if role_id else [],
    }


def create_application_thread(application) -> int:
    """Create the Discord forum thread for an application and return its id."""
    corporation = EveCorporation.objects.filter(
        corporation_id=application.corporation_id
    ).first()
    response = discord.create_forum_thread(
        channel_id=APPLICATION_CHANNEL_ID,
        title=application_thread_title(application, corporation),
        message=application_starter_message(application, corporation),
        allowed_mentions=application_starter_mentions(
            application, corporation
        ),
    )
    return int(response.json()["id"])


# A server limited to corporation members removes anyone who isn't in yet
# (discord.guild_access), so an accepted applicant is told to wait.
ACCEPTED_LEAD = "Once you're in the corporation in game, join"


def corporation_discord_line(corporation, lead: str = "Join") -> str:
    """Where to find the corporation's own Discord server, or nothing.

    Only for applicants who are in: never in the first post. The pasted
    invite goes first because it doesn't expire; the bot's does, so it
    comes with the corporation page, which always shows a current one.
    """
    if corporation is None:
        return ""
    label = f"- {lead} the {corporation.name} Discord: "
    url = public_invite_url(corporation)
    if url:
        return f"{label}{url}\n"
    url = bot_invite_url(corporation)
    if not url:
        return ""
    page = site_url(
        f"/alliance/corporations/{corporation_slug(corporation.name)}/"
    )
    return f"{label}{url} (expires; [current link]({page}))\n"


def _corporation_of(application):
    return EveCorporation.objects.filter(
        corporation_id=application.corporation_id
    ).first()


def application_accepted_message(corporation=None) -> str:
    return (
        ":tada: Your application has been accepted!\n"
        f"- Read our [alliance values]({site_url('/alliance/values/')})\n"
        "- Apply in-game\n"
        f"{corporation_discord_line(corporation, ACCEPTED_LEAD)}"
        f"- Start with the [Learning Center]({site_url('/learning/')}) "
        "for guides and certificates\n"
        "- [We are Minmatar (FL33T Alliance)]"
        "(https://www.youtube.com/watch?v=JMddiOzaDsA)"
    )


def notify_application_accepted(application) -> None:
    message = application_accepted_message(_corporation_of(application))
    discord.create_message(
        channel_id=application.discord_thread_id, message=message
    )
    discord.close_thread(channel_id=application.discord_thread_id)


def application_joined_message(corporation=None) -> str:
    return (
        ":tada: You've joined the corporation, so this application is "
        "closed. Welcome!\n"
        f"{corporation_discord_line(corporation)}"
        f"- Read our [alliance values]({site_url('/alliance/values/')})\n"
        f"- Start with the [Learning Center]({site_url('/learning/')}) "
        "for guides and certificates"
    )


def notify_application_joined(application) -> None:
    discord.create_message(
        channel_id=application.discord_thread_id,
        message=application_joined_message(_corporation_of(application)),
    )
    discord.close_thread(channel_id=application.discord_thread_id)


def application_rejected_message() -> str:
    """The applicant reads this in their thread. It never carries the
    reviewer's rejection reason or note (#3539), and points them to the
    other corporations so a no here isn't a no from the alliance."""
    return (
        ":bangbang: Your application wasn't accepted this time.\n"
        "Another corporation in the alliance may suit you better: "
        f"[find one that fits]({site_url('/alliance/corporations/list/')}) "
        "and apply there."
    )


def notify_application_rejected(application) -> None:
    message = application_rejected_message()
    discord.create_message(
        channel_id=application.discord_thread_id, message=message
    )
    discord.close_thread(channel_id=application.discord_thread_id)


def notify_application_deleted(application) -> None:
    notify_application_thread_deleted(application.discord_thread_id)


def notify_application_thread_deleted(discord_thread_id: int) -> None:
    """Deleted notice by thread id, for when the application row is gone."""
    message = ":bangbang: This application has been deleted"
    discord.create_message(channel_id=discord_thread_id, message=message)
    discord.close_thread(channel_id=discord_thread_id)


def notify_application_transferred(
    application,
    *,
    previous_corporation_id: int,
    transferred_by_username: str,
) -> None:
    """Rename the thread, refresh the starter post, and announce the transfer."""
    if not application.discord_thread_id:
        return

    previous_corporation = EveCorporation.objects.filter(
        corporation_id=previous_corporation_id
    ).first()
    new_corporation = EveCorporation.objects.filter(
        corporation_id=application.corporation_id
    ).first()
    previous_name = (
        previous_corporation.name
        if previous_corporation
        else str(previous_corporation_id)
    )
    new_name = (
        new_corporation.name
        if new_corporation
        else str(application.corporation_id)
    )

    try:
        discord.rename_thread(
            channel_id=application.discord_thread_id,
            name=application_thread_title(application, new_corporation),
        )
    except Exception as e:
        logger.error("Error renaming application discord thread: %s", e)

    # Forum starter message id matches the thread id.
    try:
        discord.update_message(
            channel_id=application.discord_thread_id,
            message_id=application.discord_thread_id,
            message=application_starter_message(application, new_corporation),
        )
    except Exception as e:
        logger.error(
            "Error updating application discord starter message: %s", e
        )

    message = (
        f":left_right_arrow: Application transferred from **{previous_name}** "
        f"to **{new_name}** by {transferred_by_username}\n"
    )
    recruiter_mention = _recruiter_role_mention(new_corporation)
    if recruiter_mention:
        message += f"{recruiter_mention}\n"
    message += application_url(application)

    try:
        discord.create_message(
            channel_id=application.discord_thread_id,
            payload={
                "content": message,
                # The new corporation's recruiters are pinged on purpose.
                "allowed_mentions": mention_only_roles(
                    recruiter_role_id(new_corporation)
                ),
            },
        )
    except Exception as e:
        logger.error("Error notifying application transfer on discord: %s", e)
