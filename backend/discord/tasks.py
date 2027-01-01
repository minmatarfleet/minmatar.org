import logging

from django.contrib.auth.models import Group, User
from django.utils import timezone

from app.celery import app
from discord import bot_permissions
from discord.client import DiscordClient

from discord.helpers import (
    find_unregistered_guild_members,
    get_discord_user,
    get_expected_nickname,
    handle_discord_guild_member_error,
    notify_technology_team,
    remove_all_roles_from_guild_member,
)
from .delivery import delivery_error
from .guilds import sync_discord_guilds
from .forwarding import boards
from .models import (
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordRole,
    DiscordUser,
)

# Registers the outbox tasks with the worker (autodiscovery only imports
# <app>.tasks).
from .outbox import (  # noqa: F401 pylint: disable=unused-import
    post_discord_message_task,
    send_discord_dm_task,
)

discord = DiscordClient()
logger = logging.getLogger(__name__)


@app.task()
def reconcile_guild_role_mappings(guild_pk: int | None = None):
    """Add and remove mapped roles on corporation and tribe servers.

    The beat calls this with no argument. Saving a mapping queues the same
    task for one guild. It never uses the module-level alliance client.
    guild_roles queues this task, so the import stays inside the function.
    """
    from discord.guild_roles import (  # pylint: disable=import-outside-toplevel
        reconcile_guild_role_mappings as reconcile,
    )

    reconcile(guild_pk)


@app.task()
def enforce_guild_member_policy(guild_pk: int | None = None):
    """Remove people a corporation's member policy doesn't allow.

    The beat calls this with no argument. Saving a policy queues the same
    task for one guild. guild_access queues this task, so the import stays
    inside the function.
    """
    from discord.guild_access import (  # pylint: disable=import-outside-toplevel
        enforce_member_policies,
    )

    try:
        enforce_member_policies(guild_pk)
    finally:
        # A server that fails its member pass must not skip every
        # corporation's exposure check for the hour.
        if guild_pk is None:
            # pylint: disable-next=import-outside-toplevel
            from discord.channel_exposure import check_channel_exposure

            check_channel_exposure()


@app.task()
def strip_departed_guild_roles(guild_pk: int | None = None):
    """Take every role off people who left a corporation's server's
    corporation, where the corporation turned that on.

    The beat calls this with no argument. Turning the option on, or
    approving a held pass, queues the same task for one guild.
    guild_departures queues this task, so the import stays inside the
    function.
    """
    from discord.guild_departures import (  # pylint: disable=import-outside-toplevel
        strip_departed_roles,
    )

    strip_departed_roles(guild_pk)


@app.task()
def snapshot_guild_roles_task(guild_pk: int):
    """Read one server's roles after a connect or a manual refresh.

    guild_roles queues this task, so the import stays inside the function.
    """
    from discord.guild_roles import (  # pylint: disable=import-outside-toplevel
        snapshot_guild_roles,
    )

    guild = DiscordGuild.objects.filter(pk=guild_pk).first()
    if guild is None:
        return
    snapshot_guild_roles(guild)


# A CEO's Refresh reads one server at most once per window (#3639).
MEMBER_LIST_REFRESH_COOLDOWN = 5 * 60


@app.task(expires=25 * 60, exclusive=25 * 60)
def snapshot_corporation_guild_members(guild_pk: int | None = None):
    """Store who is on each connected corporation server, for the Settings
    tab's "Invite missing members" (discord.guild_members)."""
    from discord.guild_members import (  # pylint: disable=import-outside-toplevel
        snapshot_corporation_guild_members as snapshot,
    )

    snapshot(guild_pk)


@app.task(cooldown=MEMBER_LIST_REFRESH_COOLDOWN)
def refresh_guild_member_list(guild_pk: int):
    """A CEO's Refresh of one server's member list."""
    from discord.guild_members import (  # pylint: disable=import-outside-toplevel
        snapshot_corporation_guild_members as snapshot,
    )

    snapshot(guild_pk)


@app.task()
def sync_discord_guilds_task():
    try:
        count = sync_discord_guilds()
        read = bot_permissions.refresh_all(DiscordClient.for_guild)
        logger.info(
            "Synced %s Discord guild(s), read the bot's role on %s",
            count,
            read,
        )
    except Exception as error:
        logger.exception("Failed to sync Discord guilds: %s", error)
        notify_technology_team("sync_discord_guilds")
        raise


@app.task()
def import_external_roles():
    roles = discord.get_roles()
    for role in roles:
        if role["managed"]:
            continue
        if role["name"] == "@everyone":
            continue
        if not Group.objects.filter(name=role["name"]).exists():
            Group.objects.create(name=role["name"])


@app.task()
def remove_roles_from_unregistered_guild_members():
    unregistered_members = find_unregistered_guild_members()
    for member in unregistered_members:
        remove_all_roles_from_guild_member(member["user"]["id"])


@app.task()
def sync_discord_users():
    failed = 0
    for user in User.objects.all():
        try:
            sync_discord_user(user.id)
        except Exception as e:
            if handle_discord_guild_member_error(
                user, e, "sync_discord_users"
            ):
                continue
            failed += 1
            logger.exception(
                "Failed to sync discord user %s: %s", user.username, e
            )
    # One alert per run, after the loop, instead of one per failing user.
    if failed:
        notify_technology_team(
            "sync_discord_users", f"{failed} user(s) failed; see logs"
        )
    return failed


@app.task()
def sync_discord_user_nicknames():
    for user in User.objects.all():
        sync_discord_nickname(user, False)


def sync_discord_nickname(user: User | int, force_update: bool):
    if isinstance(user, int):
        user_id = user
        user = User.objects.filter(id=user_id).first()
        if user is None:
            logger.info(
                "Skipping discord nickname sync; user %s no longer exists",
                user_id,
            )
            return

    logger.debug("Syncing discord nickname user %s", user.username)
    discord_user = DiscordUser.objects.filter(user_id=user.id).first()
    if discord_user is None:
        return
    expected_nickname = get_expected_nickname(user)
    logger.debug("Expected nickname: %s", expected_nickname)
    if expected_nickname is None:
        return

    if force_update or (discord_user.nickname != expected_nickname):
        logger.info(
            "Updating nickname for user %s to %s",
            user.username,
            expected_nickname,
        )
        try:
            discord.update_user(discord_user.id, nickname=expected_nickname)
            discord_user.nickname = expected_nickname
            discord_user.save()
        except Exception as e:
            if handle_discord_guild_member_error(
                user, e, "sync_discord_nickname"
            ):
                return
            logger.error(
                "Failed to update nickname for user %s: %s",
                user.username,
                e,
            )


@app.task(rate_limit="1/s")
def sync_discord_user(user_id: int):
    user = User.objects.filter(id=user_id).first()
    if user is None:
        logger.info(
            "Skipping discord user sync; user %s no longer exists", user_id
        )
        return
    discord_user = DiscordUser.objects.filter(user_id=user.id).first()
    if discord_user is None:
        return
    external_discord_user = get_discord_user(user, notify=True)
    if external_discord_user is None:
        return
    # User may have been offboarded during get_discord_user
    if not User.objects.filter(id=user_id).exists():
        return
    expected_discord_roles = DiscordRole.objects.filter(
        group__in=user.groups.all()
    )
    actual_discord_role_ids = external_discord_user["roles"]

    # add missing tracked roles to the user
    for expected_discord_role in expected_discord_roles:
        if str(expected_discord_role.role_id) not in actual_discord_role_ids:
            logger.warning(
                "User %s missing external role %s that they should have, adding",
                user.username,
                expected_discord_role.name,
            )
            discord.add_user_role(
                discord_user.id, expected_discord_role.role_id
            )
            expected_discord_role.members.add(discord_user)

    # remove excess tracked roles from the user
    for discord_role_id in actual_discord_role_ids:
        discord_role_id = int(discord_role_id)
        if not DiscordRole.objects.filter(role_id=discord_role_id).exists():
            continue
        discord_role = DiscordRole.objects.get(role_id=discord_role_id)
        if discord_role in expected_discord_roles:
            continue
        logger.warning(
            "User %s has external role %s that they should not have, removing",
            user.username,
            discord_role.name,
        )
        discord.remove_user_role(discord_user.id, discord_role_id)
        discord_role.members.remove(discord_user)


# Deduped while waiting: saves close together share one refresh, and a run
# that finds the board claimed can still queue itself again.
@app.task(bind=True, ignore_result=True, max_retries=6, expires=15 * 60)
def refresh_board(self, channel_id: int, event: str) -> None:
    """Bring one channel's board up to date."""
    busy = boards.refresh_board(channel_id, event, discord) == boards.BUSY
    # Past the retries, the 15 minute beat catches the board up.
    if busy and self.request.retries < self.max_retries:
        raise self.retry(countdown=10)


@app.task(expires=60 * 60, ignore_result=True)
def check_guild_exposure(guild_pk: int) -> None:
    """Who can see one server's alliance fleet channels, right after a
    channel was picked."""
    # pylint: disable-next=import-outside-toplevel
    from discord.channel_exposure import check_guild

    guild = DiscordGuild.objects.filter(pk=guild_pk, is_active=True).first()
    if guild is not None:
        check_guild(guild)


@app.task(expires=60 * 60, ignore_result=True)
def post_channel_ping(rule_id: int, payload: dict, context: str = "") -> bool:
    """Post a start ping in a registered channel. Never raises: the result
    is recorded on the rule."""
    rows = DiscordChannelForwardingRule.objects.filter(
        pk=rule_id, paused_at__isnull=True
    )
    row = rows.select_related("channel").first()
    if row is None:
        return False
    error = ""
    try:
        discord.create_message(row.channel.channel_id, payload=payload)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        error = delivery_error(exc)
        logger.warning("%s failed: %s", context, error, exc_info=True)
    if error:
        rows.update(last_error=error)
    else:
        rows.update(last_posted_at=timezone.now(), last_error="")
    return not error
