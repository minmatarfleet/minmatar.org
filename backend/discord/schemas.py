"""Response bodies about our bot on a Discord server, shared by the apps
whose pages show them."""

from typing import List

from ninja import Schema


class DiscordBotAbility(Schema):
    # view, invite, post, ping, roles, names, kick or read
    # (discord.bot_permissions).
    key: str
    # Needed for this use: no switch.
    always: bool = False
    # Something else on this server uses it: no switch either.
    elsewhere: bool = False
    on: bool = False


class DiscordChannelName(Schema):
    id: str
    name: str


class DiscordBotAccess(Schema):
    """What the bot may do on a server, for one use of it."""

    # corporation, campaign_ally, campaign_ours, tribe or tribe_group.
    use: str
    # The bot holds Administrator: the abilities are what it would keep.
    administrator: bool = False
    # False when Discord never answered, so the list is only a guess.
    known: bool = True
    abilities: List[DiscordBotAbility] = []
    # Private channels the site posts in that the bot only sees as an
    # administrator.
    lost_channels: List[DiscordChannelName] = []
