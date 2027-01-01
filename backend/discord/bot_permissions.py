"""What our bot may do on a Discord server, and what each use of it needs.

A server can serve more than one use (a corporation, a campaign, a tribe, a
group's second server). Each use offers a list of abilities, some of them
always on, and the person adding the bot picks the rest. The picture of what
the bot holds is read from Discord and kept on ``DiscordGuild``.

Adding the bot to a server it is already in sets its role to exactly what the
link asks for, so a link asks for what this use picked and for everything the
server's other uses need (``install_bits``). After an install the role is
read back, so the site shows what Discord did, not what was asked.

``docs/design/discord-bot-permissions/README.md`` has the table.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.utils import timezone
from ratelimit import RateLimitException

from app.cache import cache_delete, cache_get, cache_set
from discord.client import RequestDiscordClient
from discord.forwarding.matching import Owner
from discord.models import DiscordChannelForwardingRule, DiscordGuild
from discord.permissions import (
    ADMINISTRATOR,
    VIEW_CHANNEL,
    channel_permissions,
)

logger = logging.getLogger(__name__)

CREATE_INSTANT_INVITE = 1 << 0
KICK_MEMBERS = 1 << 1
SEND_MESSAGES = 1 << 11
EMBED_LINKS = 1 << 14
READ_MESSAGE_HISTORY = 1 << 16
MENTION_EVERYONE = 1 << 17
MANAGE_NICKNAMES = 1 << 27
MANAGE_ROLES = 1 << 28

VIEW = "view"
INVITE = "invite"
POST = "post"
PING = "ping"
ROLES = "roles"
NAMES = "names"
KICK = "kick"
READ = "read"

ABILITIES = {
    VIEW: VIEW_CHANNEL,
    INVITE: CREATE_INSTANT_INVITE,
    POST: SEND_MESSAGES | EMBED_LINKS,
    PING: MENTION_EVERYONE,
    ROLES: MANAGE_ROLES,
    NAMES: MANAGE_NICKNAMES,
    KICK: KICK_MEMBERS,
    READ: READ_MESSAGE_HISTORY,
}

ALWAYS = "always"
ON = "on"
OFF = "off"

CORPORATION = "corporation"
CAMPAIGN_ALLY = "campaign_ally"
CAMPAIGN_OURS = "campaign_ours"
TRIBE = "tribe"
TRIBE_GROUP = "tribe_group"
ALERTS = "alerts"
ASSISTANT = "assistant"

# What each use offers, in the order the page lists it, and how it starts.
OFFERED = {
    CORPORATION: {
        VIEW: ALWAYS,
        INVITE: ON,
        POST: OFF,
        PING: OFF,
        ROLES: OFF,
        NAMES: OFF,
        KICK: OFF,
    },
    CAMPAIGN_ALLY: {VIEW: ALWAYS, POST: ALWAYS, PING: ON},
    CAMPAIGN_OURS: {
        VIEW: ALWAYS,
        POST: ALWAYS,
        PING: ON,
        ROLES: ON,
        INVITE: ON,
        READ: OFF,
    },
    TRIBE: {VIEW: ALWAYS, ROLES: ON, NAMES: OFF},
    TRIBE_GROUP: {
        VIEW: ALWAYS,
        ROLES: ON,
        INVITE: ON,
        NAMES: OFF,
        KICK: OFF,
    },
}

# Uses nobody picks on a list: the site or our assistant posts there, so every
# link to that server keeps these.
FIXED = {
    ALERTS: {VIEW: ALWAYS, POST: ALWAYS, PING: ALWAYS},
    ASSISTANT: {VIEW: ALWAYS, POST: ALWAYS, READ: ALWAYS},
}

# One live read per server in this many seconds, however often a page polls.
READ_EVERY = 20


@dataclass(frozen=True)
class Use:
    """One thing on the site that needs the bot on a server."""

    kind: str
    pk: int
    name: str
    # Abilities the site is set up to use there today.
    in_use: frozenset = field(default_factory=frozenset)


@dataclass
class BotRoles:
    """The bot's own roles on a server, as Discord just returned them."""

    user_id: int
    role_ids: list[int]
    roles: list[dict]

    @property
    def bits(self) -> int:
        """From the roles it was given, not from @everyone: that is what an
        install sets and what can be taken away."""
        held = set(self.role_ids)
        bits = 0
        for role in self.roles:
            if int(role["id"]) in held:
                bits |= int(role.get("permissions") or 0)
        return bits


def bits_of(abilities) -> int:
    bits = 0
    for key in abilities:
        bits |= ABILITIES[key]
    return bits


def holds(bits: int, ability: str) -> bool:
    return bits & ABILITIES[ability] == ABILITIES[ability]


def lacks(guild: DiscordGuild, ability: str) -> bool:
    """Discord said the bot's roles don't include this. False while nothing
    was read yet."""
    bits = guild.bot_permissions
    if bits is None or bits & ADMINISTRATOR:
        return False
    return not holds(bits, ability)


# --- who uses a server -----------------------------------------------------


@dataclass
class _Posting:
    """Who posts where, for the servers being looked at."""

    # (corporation pk, guild pk) with a forwarding rule.
    corporation_rules: set
    # guild pks with an alliance forwarding rule.
    alliance_rules: set
    # guild ids our assistant may post on.
    assistant: set


def _corporation_uses(guild: DiscordGuild, posting: _Posting) -> list[Use]:
    mapped = bool(guild.role_mappings.all()) or any(
        row.role_id for row in guild.added_corporations.all()
    )
    uses = []
    for corporation in guild.corporations.all():
        in_use = {VIEW, INVITE}
        if (corporation.pk, guild.pk) in posting.corporation_rules:
            in_use |= {POST, PING}
        if mapped:
            in_use |= {ROLES, NAMES}
        if guild.strip_roles_on_leave:
            in_use.add(ROLES)
        if guild.member_action == DiscordGuild.MEMBER_ACTION_REMOVE:
            in_use.add(KICK)
        uses.append(
            Use(
                CORPORATION,
                corporation.corporation_id,
                corporation.name,
                frozenset(in_use),
            )
        )
    return uses


def _tribe_uses(guild: DiscordGuild) -> list[Use]:
    in_use = {VIEW}
    if guild.role_mappings.all():
        in_use |= {ROLES, NAMES}
    uses = [
        Use(TRIBE, tribe.pk, tribe.name, frozenset(in_use))
        for tribe in guild.tribes.all()
    ]
    for binding in guild.tribe_group_bindings.all():
        group = binding.tribe_group
        # Seats are joined, given the role, named and taken away again.
        uses.append(
            Use(
                TRIBE_GROUP,
                group.pk,
                group.name,
                frozenset({VIEW, ROLES, INVITE, NAMES, KICK}),
            )
        )
        if binding.alert_channel_id:
            uses.append(Use(ALERTS, group.pk, group.name))
    return uses


def _site_uses(guild: DiscordGuild, posting: _Posting) -> list[Use]:
    uses = []
    if guild.pk in posting.alliance_rules:
        uses.append(Use(ALERTS, 0, "Alliance alerts"))
    if guild.guild_id in posting.assistant:
        uses.append(Use(ASSISTANT, 0, "Our assistant"))
    return uses


def _campaign_uses(guild_ids: list[int]) -> dict[int, list[Use]]:
    """By guild id: the servers campaigns are run from, and the linked ones."""
    # campaigns imports discord at load time.
    from campaigns.models import (  # pylint: disable=C0415
        Campaign,
        CampaignDiscordLink,
    )
    from campaigns.services.discord_posts import (  # pylint: disable=C0415
        POSTING_STATUSES,
    )

    uses = defaultdict(list)
    for campaign in Campaign.objects.filter(
        coordination_guild_id__in=guild_ids, status__in=POSTING_STATUSES
    ):
        uses[campaign.coordination_guild_id].append(
            Use(
                CAMPAIGN_OURS,
                campaign.pk,
                campaign.name,
                frozenset({VIEW, POST, PING, ROLES, INVITE}),
            )
        )
    for link in CampaignDiscordLink.objects.filter(
        guild_id__in=guild_ids, campaign__status__in=POSTING_STATUSES
    ).select_related("campaign"):
        uses[link.guild_id].append(
            Use(
                CAMPAIGN_ALLY,
                link.campaign_id,
                link.campaign.name,
                frozenset({VIEW, POST, PING}),
            )
        )
    return uses


def _posting(guilds: list[DiscordGuild]) -> _Posting:
    from agent_access.models import (  # pylint: disable=C0415
        AgentDiscordPostTarget,
    )

    rules = DiscordChannelForwardingRule.objects.filter(
        channel__guild__in=guilds
    )
    return _Posting(
        corporation_rules=set(
            rules.filter(corporation__isnull=False).values_list(
                "corporation_id", "channel__guild_id"
            )
        ),
        alliance_rules=set(
            rules.filter(owner=Owner.ALLIANCE).values_list(
                "channel__guild_id", flat=True
            )
        ),
        assistant={
            int(guild_id)
            for guild_id in AgentDiscordPostTarget.objects.filter(
                guild_id__in=[str(guild.guild_id) for guild in guilds]
            ).values_list("guild_id", flat=True)
        },
    )


def uses_by_server(guilds) -> dict[int, list[Use]]:
    """Every use of these servers, by the guild's pk, in a fixed number of
    queries."""
    # Read again rather than prefetched onto the caller's own rows, where a
    # later link would not show.
    found = list(
        DiscordGuild.objects.filter(
            pk__in=[guild.pk for guild in guilds]
        ).prefetch_related(
            "corporations",
            "tribes",
            "role_mappings",
            "added_corporations",
            "tribe_group_bindings__tribe_group",
        )
    )
    posting = _posting(found)
    campaigns = _campaign_uses([guild.guild_id for guild in found])
    return {
        guild.pk: [
            *_corporation_uses(guild, posting),
            *_tribe_uses(guild),
            *campaigns[guild.guild_id],
            *_site_uses(guild, posting),
        ]
        for guild in found
    }


def guild_uses(guild: DiscordGuild) -> list[Use]:
    return uses_by_server([guild]).get(guild.pk, [])


def is_main_server(guild_id: int) -> bool:
    return (
        guild_id == int(settings.DISCORD_GUILD_ID or 0)
        or DiscordGuild.objects.filter(
            guild_id=guild_id, is_primary=True
        ).exists()
    )


# --- what a link asks for --------------------------------------------------


def starts_on(
    kind: str, guild: DiscordGuild | None, in_use=frozenset()
) -> set[str]:
    """The abilities that are on for this use: what the bot holds, or, where
    it isn't there yet or can do everything, the use's own start."""
    bits = guild.bot_permissions if guild is not None else None
    on = set()
    for key, start in (OFFERED.get(kind) or FIXED[kind]).items():
        if start == ALWAYS:
            on.add(key)
        elif bits is None or bits & ADMINISTRATOR:
            if start == ON or key in in_use:
                on.add(key)
        elif holds(bits, key):
            on.add(key)
    return on


def _own_start(
    guild: DiscordGuild | None, kind: str, owner_pk: int
) -> set[str]:
    """How the list stands for one use of a server, or of none yet."""
    if guild is None:
        return starts_on(kind, None)
    in_use = next(
        (
            use.in_use
            for use in guild_uses(guild)
            if (use.kind, use.pk) == (kind, owner_pk)
        ),
        frozenset(),
    )
    return starts_on(kind, guild, in_use)


def picked(kind: str, allow: str) -> set[str]:
    """The abilities a connect link asks for: what the page sent, kept to
    what the use offers."""
    wanted = {key.strip() for key in allow.split(",")}
    on = {
        key
        for key, start in OFFERED[kind].items()
        if start == ALWAYS or key in wanted
    }
    if PING in on and POST in OFFERED[kind]:
        on.add(POST)
    return on


def always_or_on(kind: str) -> set[str]:
    """What a use has on before anyone picks."""
    return {
        key
        for key, start in (OFFERED.get(kind) or FIXED[kind]).items()
        if start != OFF
    }


def used_by_others(
    guild: DiscordGuild | None, kind: str, owner_pk: int
) -> set[str]:
    """Abilities a link for this use keeps for the server's other uses.

    Where both can pick an ability and the other isn't set up for it, this
    use's own pick decides; else neither could ever turn it off.
    """
    if guild is None:
        return set()
    unread = guild.bot_permissions is None or guild.bot_is_administrator
    kept = set()
    for use in guild_uses(guild):
        if (use.kind, use.pk) == (kind, owner_pk):
            continue
        offered = OFFERED.get(use.kind) or FIXED[use.kind]
        kept |= {
            key
            for key in starts_on(use.kind, guild, use.in_use)
            if unread
            or key in use.in_use
            or offered[key] == ALWAYS
            or key not in OFFERED[kind]
        }
    return kept


def needed_by_others(
    guild: DiscordGuild | None, kind: str, owner_pk: int
) -> int:
    """What the server's other uses need, so a link keeps it."""
    return bits_of(used_by_others(guild, kind, owner_pk))


def install_bits(
    guild: DiscordGuild | None, kind: str, owner_pk: int, allow: str | None
) -> int:
    """A link without picks (``allow`` None: "Add the bot again") keeps what
    the list shows."""
    own = (
        _own_start(guild, kind, owner_pk)
        if allow is None
        else picked(kind, allow)
    )
    return bits_of(own) | needed_by_others(guild, kind, owner_pk)


def authorize_url(
    *,
    state: str,
    redirect_uri: str,
    permissions: int,
    guild_id: int | None = None,
) -> str:
    """Discord's page for adding the bot, or for changing its role.

    Our Discord application requires the OAuth2 code grant, so a plain
    ``scope=bot`` link is refused: the install comes back to our callback
    with a code. ``guild_id`` fixes the server, so a change can't land on
    another one.
    """
    if permissions & ADMINISTRATOR:
        raise ValueError("A bot link never asks for Administrator")
    query = {
        "client_id": settings.DISCORD_CLIENT_ID,
        "scope": "bot",
        "permissions": permissions,
        # A server install, not a user install.
        "integration_type": 0,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": state,
    }
    if guild_id:
        query["guild_id"] = guild_id
        query["disable_guild_select"] = "true"
    return f"https://discord.com/oauth2/authorize?{urlencode(query)}"


def wider_bits(
    guild_id, requested: int, kind: str, owner_pk: int
) -> int | None:
    """Permissions to ask for again, when the server someone picked on
    Discord's page already uses the bot for something the link left out.

    The server is only known once Discord sends the person back. Exchanging
    the code is what sets the role, so a callback checks this first and
    sends them round once more. None when the link asked for enough.
    """
    guild = (
        DiscordGuild.objects.filter(guild_id=int(guild_id)).first()
        if str(guild_id or "").isdigit()
        else None
    )
    if guild is None or not guild.is_active:
        return None
    if not guild_uses(guild):
        return None
    refresh(guild)
    others = needed_by_others(guild, kind, owner_pk)
    return requested | others if others & ~requested else None


# --- reading Discord -------------------------------------------------------


def read_bot_roles(guild: DiscordGuild, client=None) -> BotRoles | None:
    """Ask Discord for the bot's roles and store what they allow. None when
    Discord didn't answer; what was stored stays."""
    client = client or RequestDiscordClient.for_guild(guild.guild_id)
    try:
        me = client.get_current_user()
        member = client.get_user(me["id"])
        roles = client.get_roles()
        found = BotRoles(
            user_id=int(me["id"]),
            role_ids=[int(role_id) for role_id in member.get("roles") or []],
            roles=list(roles),
        )
        bits = found.bits
    except (
        requests.RequestException,
        RateLimitException,
        # Refused inside tests.
        RuntimeError,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
    ) as error:
        logger.info(
            "Couldn't read the bot's role on guild %s: %s",
            guild.guild_id,
            error,
        )
        return None
    store_bot_permissions(guild, bits)
    return found


def store_bot_permissions(guild: DiscordGuild, bits: int | None) -> None:
    guild.bot_permissions = bits
    guild.bot_permissions_at = timezone.now()
    guild.bot_is_administrator = bool((bits or 0) & ADMINISTRATOR)
    guild.save(
        update_fields=[
            "bot_permissions",
            "bot_permissions_at",
            "bot_is_administrator",
            "updated_at",
        ]
    )


def _read_key(guild: DiscordGuild) -> str:
    return f"discord:bot_roles:v1:{guild.pk}"


def refresh(guild: DiscordGuild, *, force: bool = False) -> BotRoles | None:
    """The bot's roles as Discord has them: a live read, kept for
    ``READ_EVERY`` seconds unless forced. None when Discord didn't answer,
    which is kept as long, so an outage doesn't hold up every page."""
    if force:
        cache_delete(ADMINISTRATOR_KEY)
    else:
        kept = cache_get(_read_key(guild))
        if kept is not None:
            return BotRoles(**kept) if kept else None
    found = read_bot_roles(guild)
    cache_set(_read_key(guild), asdict(found) if found else {}, READ_EVERY)
    return found


ADMINISTRATOR_KEY = "discord:bot_administrator_on:v1"


def administrator_on() -> set[int]:
    """Ids of the servers the bot is an administrator on: one live call for
    all of them, else what was last stored."""
    known = cache_get(ADMINISTRATOR_KEY)
    if known is not None:
        return set(known)
    try:
        found = [
            int(row["id"])
            for row in RequestDiscordClient.for_guild(0).get_bot_guilds_raw()
            if int(row.get("permissions") or 0) & ADMINISTRATOR
        ]
    except (
        requests.RequestException,
        RuntimeError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        logger.info("Couldn't read the bot's servers: %s", error)
        found = list(
            DiscordGuild.objects.filter(
                is_active=True, bot_is_administrator=True
            ).values_list("guild_id", flat=True)
        )
    cache_set(ADMINISTRATOR_KEY, found, READ_EVERY)
    return set(found)


def refresh_all(client_for) -> int:
    """Read every server the bot is in (the guild sync, in Celery)."""
    read = 0
    for guild in DiscordGuild.objects.filter(is_active=True):
        if read_bot_roles(guild, client_for(guild.guild_id)) is not None:
            read += 1
    return read


# --- private channels ------------------------------------------------------


def _posting_channels(guild: DiscordGuild) -> set[int]:
    """Channels the site is set to post in on this server."""
    from agent_access.models import (  # pylint: disable=C0415
        AgentDiscordPostTarget,
    )

    ids = set(
        DiscordChannelForwardingRule.objects.filter(
            channel__guild=guild
        ).values_list("channel__channel_id", flat=True)
    )
    ids |= {
        int(channel_id)
        for channel_id in AgentDiscordPostTarget.objects.filter(
            guild_id=str(guild.guild_id)
        )
        .exclude(channel_id="")
        .values_list("channel_id", flat=True)
        if channel_id.isdigit()
    }
    ids |= set(
        guild.tribe_group_bindings.filter(
            alert_channel_id__isnull=False
        ).values_list("alert_channel_id", flat=True)
    )
    if guild.is_primary:
        ids |= _main_server_channels()
    return ids


# Settings that name a channel of the main server.
MAIN_CHANNEL_SETTINGS = (
    "DISCORD_PEOPLE_TEAM_CHANNEL_ID",
    "DISCORD_TECHNOLOGY_TEAM_CHANNEL_ID",
    "DISCORD_APPLICATION_CHANNEL_ID",
    "DISCORD_STRUCTURE_PINGS_CHANNEL_ID",
    "DISCORD_INDUSTRY_CHANNEL_ID",
    "DISCORD_AARS_FORUM_CHANNEL_ID",
    "DISCORD_HELP_CHANNEL_ID",
    "DISCORD_PRIVATE_FLEET_CHANNEL_ID",
)


def _main_server_channels() -> set[int]:
    from tribes.models import Tribe, TribeGroup  # pylint: disable=C0415

    ids = {
        int(getattr(settings, name, 0) or 0) for name in MAIN_CHANNEL_SETTINGS
    }
    for model in (Tribe, TribeGroup):
        ids |= set(
            model.objects.filter(discord_channel_id__isnull=False).values_list(
                "discord_channel_id", flat=True
            )
        )
    return ids - {0}


def lost_channels(
    guild: DiscordGuild, bot: BotRoles, bits: int, client=None
) -> list[dict] | None:
    """Channels the site posts in that the bot would no longer reach with
    only ``bits``: Administrator sees every private channel. None when
    Discord didn't answer."""
    wanted = _posting_channels(guild)
    if not wanted:
        return []
    client = client or RequestDiscordClient.for_guild(guild.guild_id)
    try:
        channels = client.get_guild_channels_raw(guild.guild_id)
    except (requests.RequestException, RateLimitException, RuntimeError):
        return None
    held = set(bot.role_ids)
    roles = [
        (
            {**role, "permissions": str(bits)}
            if int(role["id"]) in held
            else role
        )
        for role in bot.roles
    ]
    lost = []
    for channel in channels:
        if int(channel["id"]) not in wanted:
            continue
        perms = channel_permissions(
            guild_id=guild.guild_id,
            user_id=bot.user_id,
            roles=roles,
            member_role_ids=bot.role_ids,
            overwrites=channel.get("permission_overwrites") or [],
        )
        if not perms & VIEW_CHANNEL or not perms & SEND_MESSAGES:
            lost.append(
                {
                    "id": str(channel["id"]),
                    "name": str(channel.get("name") or ""),
                }
            )
    return sorted(lost, key=lambda row: row["name"])


def _lost_kept(
    guild: DiscordGuild, bot: BotRoles, bits: int
) -> list[dict] | None:
    """``lost_channels``, asked at most once per ``READ_EVERY`` seconds."""
    key = f"discord:bot_lost_channels:v1:{guild.pk}:{bits}"
    kept = cache_get(key)
    if kept is None:
        kept = {"lost": lost_channels(guild, bot, bits)}
        cache_set(key, kept, READ_EVERY)
    return kept["lost"]


# --- what a page shows -----------------------------------------------------


def access_out(
    kind: str, owner_pk: int = 0, guild: DiscordGuild | None = None
) -> dict:
    """The list "What the bot can do" for one use, read from Discord first.

    With no server it is the list someone picks from before adding the bot.
    """
    if guild is None:
        on = starts_on(kind, None)
        return _access(kind, on)
    bot = refresh(guild)
    others = used_by_others(guild, kind, owner_pk)
    on = _own_start(guild, kind, owner_pk) | (others & set(OFFERED[kind]))
    administrator = bool(guild.bot_is_administrator)
    lost = []
    if administrator and bot is not None:
        lost = _lost_kept(guild, bot, bits_of(on | others))
    return _access(
        kind,
        on,
        elsewhere=others,
        administrator=administrator,
        # Discord answered: what this shows is how it is now.
        known=bot is not None and lost is not None,
        lost=lost,
    )


def _access(
    kind: str,
    on: set[str],
    *,
    elsewhere: set | frozenset = frozenset(),
    administrator: bool = False,
    known: bool = True,
    lost: list | None = None,
) -> dict:
    return {
        "use": kind,
        "administrator": administrator,
        "known": known,
        "abilities": [
            {
                "key": key,
                "always": start == ALWAYS,
                "elsewhere": start != ALWAYS and key in elsewhere,
                "on": key in on,
            }
            for key, start in OFFERED[kind].items()
        ],
        "lost_channels": lost or [],
    }
