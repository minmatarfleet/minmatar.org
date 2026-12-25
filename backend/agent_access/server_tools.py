"""Creating and editing our Discord server's channels and roles.

BearThatCares, Dec 24, 2026: assistants create and edit channels, and
"deleting channels and stuff needs a human". So nothing here deletes, and
nothing hands out a right that would let someone else delete, moderate or
ping everyone: `PERMISSIONS` is the whole list of what can be granted.

Only a superuser's own admin sign-in gets these (`pilot.ADMIN_TOOLS`), only
for the main server (`DISCORD_GUILD_ID`), under the same write switch, limits
and read blocks as posting. An edit answers with the values before and after,
and Discord's audit log names who asked.
"""

from __future__ import annotations

from django.conf import settings

from discord.guild_roles import EVERY_MEMBER_PERMISSIONS
from discord.models import DiscordRole
from tribes.helpers.discord_channels import forget_channels

from . import discord_api
from .discord_api import AgentDiscordError, snowflake
from .tools import (
    Context,
    Tool,
    ToolRefused,
    check_channel,
    check_guild,
    check_server_write,
    is_blocked,
)

CATEGORY = 4
KINDS = {
    "text": 0,
    "voice": 2,
    "category": CATEGORY,
    "announcement": 5,
    "stage": 13,
    "forum": 15,
}
KIND_NAMES = {number: name for name, number in KINDS.items()}
VOICE = {KINDS["voice"], KINDS["stage"]}
WITH_TOPIC = {KINDS["text"], KINDS["announcement"], KINDS["forum"]}
WITH_SLOWMODE = {KINDS["text"], KINDS["forum"], *VOICE}

# What a role or member can be allowed or refused in a channel. No right to
# manage, moderate, delete or ping everyone is here.
PERMISSIONS = {
    "view_channel": 1 << 10,
    "send_messages": 1 << 11,
    "embed_links": 1 << 14,
    "attach_files": 1 << 15,
    "read_message_history": 1 << 16,
    "add_reactions": 1 << 6,
    "use_external_emojis": 1 << 18,
    "use_application_commands": 1 << 31,
    "create_public_threads": 1 << 35,
    "create_private_threads": 1 << 36,
    "send_messages_in_threads": 1 << 38,
    "connect": 1 << 20,
    "speak": 1 << 21,
    "stream": 1 << 9,
    "use_voice_activity": 1 << 25,
    "priority_speaker": 1 << 8,
}
OTHER = "other rights, set on Discord"
ROLE, MEMBER = 0, 1
MAX_NAME = 100
MAX_TOPIC = 1024
MAX_SLOWMODE = 21600


# Checks -------------------------------------------------------------------


def _our_server(ctx: Context) -> str:
    return check_guild(ctx, str(settings.DISCORD_GUILD_ID))


def _our_channel(ctx: Context, channel_id) -> dict:
    channel = check_channel(ctx, channel_id)
    if channel["guild_id"] != str(settings.DISCORD_GUILD_ID):
        raise ToolRefused("Only the main Minmatar Fleet server can be changed")
    if channel.get("type") not in KIND_NAMES:
        raise ToolRefused("That kind of channel can't be changed here")
    return channel


def _text(args: dict, name: str, limit: int) -> str:
    value = args[name]
    if not isinstance(value, str):
        raise ToolRefused(f"{name} must be text")
    value = value.strip()
    if len(value) > limit:
        raise ToolRefused(f"{name} is over {limit} characters")
    return value


def _name(args: dict) -> str:
    name = _text(args, "name", MAX_NAME) if "name" in args else ""
    if not name:
        raise ToolRefused("name is required")
    return name


def _number(args: dict, name: str, most: int) -> int:
    value = args[name]
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 0 <= value <= most
    ):
        raise ToolRefused(f"{name} must be a whole number from 0 to {most}")
    return value


def _switch(args: dict, name: str) -> bool:
    if not isinstance(args[name], bool):
        raise ToolRefused(f"{name} must be true or false")
    return args[name]


def _asked_by(ctx: Context) -> str:
    return f"Asked by {ctx.key.name} through an AI assistant"


def _done(change, looking: str):
    """Run one change; when Discord never answers, say it may be there."""
    try:
        return change()
    except AgentDiscordError as e:
        if e.status is None or e.status >= 500:
            raise ToolRefused(
                "Discord did not confirm it, so it may be done. Look with "
                f"{looking} before trying again."
            ) from e
        if e.status == 403:
            raise ToolRefused("Discord doesn't let the bot do that") from e
        raise


# Channels -----------------------------------------------------------------


def _permission_names(bits) -> list[str]:
    bits = int(bits or 0)
    names = [name for name, bit in PERMISSIONS.items() if bits & bit]
    if bits & ~sum(PERMISSIONS.values()):
        names.append(OTHER)
    return names


def _overwrite(overwrite: dict) -> dict:
    return {
        "id": overwrite["id"],
        "is": "role" if int(overwrite["type"]) == ROLE else "member",
        "allow": _permission_names(overwrite.get("allow")),
        "deny": _permission_names(overwrite.get("deny")),
    }


def _shown(channel: dict) -> dict:
    kind = channel.get("type")
    out = {
        "id": channel["id"],
        "name": channel.get("name"),
        "kind": KIND_NAMES.get(kind),
        "category_id": channel.get("parent_id"),
        "position": channel.get("position"),
    }
    if kind in WITH_TOPIC:
        out["topic"] = channel.get("topic") or ""
        out["age_restricted"] = bool(channel.get("nsfw"))
    if kind in WITH_SLOWMODE:
        out["slowmode_seconds"] = channel.get("rate_limit_per_user") or 0
    if kind in VOICE:
        out["user_limit"] = channel.get("user_limit") or 0
    out["permissions"] = [
        _overwrite(o) for o in channel.get("permission_overwrites") or []
    ]
    return out


def _category(ctx: Context, category_id) -> dict:
    """The category, without leaving it as the call's channel in the log."""
    changing = ctx.channel_id
    category = _our_channel(ctx, category_id)
    ctx.channel_id = changing
    if category["type"] != CATEGORY:
        raise ToolRefused("category_id is not a category")
    return category


SETTINGS = {
    # argument: (Discord's field, the kinds that have it, how to read it)
    "topic": (
        "topic",
        WITH_TOPIC,
        lambda args: _text(args, "topic", MAX_TOPIC),
    ),
    "age_restricted": (
        "nsfw",
        WITH_TOPIC,
        lambda args: _switch(args, "age_restricted"),
    ),
    "slowmode_seconds": (
        "rate_limit_per_user",
        WITH_SLOWMODE,
        lambda args: _number(args, "slowmode_seconds", MAX_SLOWMODE),
    ),
    "user_limit": (
        "user_limit",
        VOICE,
        lambda args: _number(args, "user_limit", 99),
    ),
    "position": (
        "position",
        set(KIND_NAMES),
        lambda args: _number(args, "position", 500),
    ),
}


def _settings(args: dict, kind: int) -> dict:
    payload = {}
    for name, (field, kinds, read) in SETTINGS.items():
        if name not in args:
            continue
        if kind not in kinds:
            raise ToolRefused(f"A {KIND_NAMES[kind]} channel has no {name}")
        payload[field] = read(args)  # pylint: disable=not-callable
    return payload


def create_channel(ctx: Context, args: dict) -> dict:
    guild_id = _our_server(ctx)
    name = _name(args)
    if not isinstance(args.get("kind"), str) or args["kind"] not in KINDS:
        raise ToolRefused(f"kind must be one of {', '.join(KINDS)}")
    kind = KINDS[args["kind"]]
    payload = {"name": name, "type": kind, **_settings(args, kind)}
    parent_id = None
    # An empty id is a mistake: without a category everyone sees the channel.
    if "category_id" in args:
        if kind == CATEGORY:
            raise ToolRefused("A category can't be in a category")
        category = _category(ctx, args["category_id"])
        parent_id = category["id"]
        payload["parent_id"] = parent_id
        # A private category's channels are private from the first moment.
        payload["permission_overwrites"] = [
            {k: o[k] for k in ("id", "type", "allow", "deny")}
            for o in category.get("permission_overwrites") or []
        ]
    if "private" in args and _switch(args, "private"):
        payload["permission_overwrites"] = _private(
            guild_id, payload.get("permission_overwrites") or []
        )
    check_server_write(ctx)
    same = name.lower().replace(" ", "-")
    for channel in discord_api.get(f"/guilds/{guild_id}/channels") or []:
        if (
            channel.get("type") == kind
            and channel.get("parent_id") == parent_id
            and (channel.get("name") or "").lower().replace(" ", "-") == same
        ):
            raise ToolRefused("There is one with that name there already")
    made = _done(
        lambda: discord_api.create_channel(guild_id, payload, _asked_by(ctx)),
        "list_channels",
    )
    ctx.channel_id = made["id"]
    forget_channels()
    return {
        "created": _shown(made),
        "url": f"https://discord.com/channels/{guild_id}/{made['id']}",
    }


def _private(guild_id: str, overwrites: list) -> list:
    """The same, with nobody let in: not everyone (the role with the
    server's id), nor whoever the category lets in."""
    view = PERMISSIONS["view_channel"]
    overwrites = [
        {**o, "allow": str(int(o["allow"]) & ~view)} for o in overwrites
    ]
    everyone = next(
        (o for o in overwrites if o["id"] == guild_id),
        {"id": guild_id, "type": ROLE, "allow": "0", "deny": "0"},
    )
    closed = {
        **everyone,
        "allow": str(int(everyone["allow"]) & ~view),
        "deny": str(int(everyone["deny"]) | view),
    }
    return [closed, *(o for o in overwrites if o["id"] != guild_id)]


def edit_channel(ctx: Context, args: dict) -> dict:
    channel = _our_channel(ctx, args.get("channel_id"))
    kind = channel["type"]
    payload = _settings(args, kind)
    if "name" in args:
        payload["name"] = _name(args)
    if "category_id" in args:
        if kind == CATEGORY:
            raise ToolRefused("A category can't be in a category")
        payload["parent_id"] = _category(ctx, args["category_id"])["id"]
    if not payload:
        raise ToolRefused("Say what to change")
    check_server_write(ctx)
    before = _shown(channel)
    after = _done(
        lambda: discord_api.edit_channel(
            channel["id"], payload, _asked_by(ctx)
        ),
        "get_channel_settings",
    )
    forget_channels()
    return {"before": before, "after": _shown(after)}


def get_channel_settings(ctx: Context, args: dict) -> dict:
    return _shown(_our_channel(ctx, args.get("channel_id")))


# Who may use a channel ----------------------------------------------------


def _permission_bits(args: dict, name: str) -> int:
    value = args.get(name) or []
    if not isinstance(value, list) or any(
        not isinstance(p, str) or p not in PERMISSIONS for p in value
    ):
        raise ToolRefused(
            f"{name} takes these permissions: {', '.join(PERMISSIONS)}. "
            "Others are set on Discord by a person."
        )
    return sum({PERMISSIONS[p] for p in value})


def _target(guild_id: str, args: dict) -> tuple[str, int]:
    if bool(args.get("role_id")) == bool(args.get("user_id")):
        raise ToolRefused("Give role_id or user_id, one of them")
    if args.get("user_id"):
        user_id = snowflake(args["user_id"], "user_id")
        discord_api.get(f"/guilds/{guild_id}/members/{user_id}")
        return user_id, MEMBER
    return _role(guild_id, args["role_id"])["id"], ROLE


def _same_permissions(one: dict, other: dict) -> bool:
    def rights(channel: dict) -> set:
        return {
            (o["id"], int(o["allow"]), int(o["deny"]))
            for o in channel.get("permission_overwrites") or []
        }

    return rights(one) == rights(other)


def _synced(ctx: Context, category: dict) -> list[str]:
    """The channels that follow this category: Discord changes them with it
    for as long as their permissions are the same."""
    guild_id = category["guild_id"]
    found = [
        channel
        for channel in discord_api.get(f"/guilds/{guild_id}/channels") or []
        if channel.get("parent_id") == category["id"]
        and _same_permissions(channel, category)
    ]
    if any(is_blocked(guild_id, channel["id"]) for channel in found):
        raise ToolRefused(
            "A channel that is blocked for agents would change with this "
            "category. A person changes it on Discord."
        )
    return [f"{channel.get('name')} ({channel['id']})" for channel in found]


def set_channel_permissions(ctx: Context, args: dict) -> dict:
    """Changes only what is named; the target's other rights there stay."""
    channel = _our_channel(ctx, args.get("channel_id"))
    allow = _permission_bits(args, "allow")
    deny = _permission_bits(args, "deny")
    default = _permission_bits(args, "default")
    if allow & deny or allow & default or deny & default:
        raise ToolRefused("A permission can be in only one of the lists")
    named = allow | deny | default
    if not named:
        raise ToolRefused("Say what to allow, deny or set to default")
    target_id, target_type = _target(channel["guild_id"], args)
    synced = _synced(ctx, channel) if channel["type"] == CATEGORY else []
    agreed = "synced_too" in args and _switch(args, "synced_too")
    if synced and not agreed:
        raise ToolRefused(
            f"These channels follow the category and would change too: "
            f"{', '.join(synced)}. If the person agrees, call it again with "
            "synced_too true."
        )
    check_server_write(ctx)
    now = next(
        (
            o
            for o in channel.get("permission_overwrites") or []
            if o["id"] == target_id
        ),
        {"id": target_id, "type": target_type, "allow": "0", "deny": "0"},
    )
    new = {
        "id": target_id,
        "type": target_type,
        "allow": str(int(now["allow"]) & ~named | allow),
        "deny": str(int(now["deny"]) & ~named | deny),
    }
    _done(
        lambda: discord_api.set_overwrite(
            channel["id"],
            target_id,
            {k: new[k] for k in ("type", "allow", "deny")},
            _asked_by(ctx),
        ),
        "get_channel_settings",
    )
    return {
        "channel_id": channel["id"],
        "before": _overwrite(now),
        "after": _overwrite(new),
        "changed_too": synced,
    }


# Roles --------------------------------------------------------------------


def _role(guild_id: str, role_id) -> dict:
    role_id = snowflake(role_id, "role_id")
    for role in discord_api.get(f"/guilds/{guild_id}/roles") or []:
        if role["id"] == role_id:
            return role
    raise ToolRefused("The main server has no such role")


def _check_role_name_free(guild_id: str, name: str, own_id: str = "") -> None:
    """The site finds its roles by name (discord/signals.py), so two with
    one name could give the wrong one out."""
    for role in discord_api.get(f"/guilds/{guild_id}/roles") or []:
        taken = (role.get("name") or "").lower() == name.lower()
        if taken and role["id"] != own_id:
            raise ToolRefused(
                f"There is a role with that name already: {role['id']}"
            )


def _role_look(args: dict) -> dict:
    payload = {}
    if "color" in args:
        color = _text(args, "color", 7).lstrip("#")
        try:
            payload["color"] = int(color, 16) if len(color) == 6 else -1
        except ValueError:
            payload["color"] = -1
        if payload["color"] < 0:
            raise ToolRefused("color is a hex color such as #b3261e")
    if "show_separately" in args:
        payload["hoist"] = _switch(args, "show_separately")
    return payload


def _shown_role(role: dict) -> dict:
    return {
        "id": role["id"],
        "name": role.get("name"),
        "color": f"#{int(role.get('color') or 0):06x}",
        "show_separately": bool(role.get("hoist")),
        "mentionable": bool(role.get("mentionable")),
    }


def create_role(ctx: Context, args: dict) -> dict:
    guild_id = _our_server(ctx)
    name = _name(args)
    # Without this Discord copies what @everyone may do.
    payload = {"name": name, "permissions": "0", **_role_look(args)}
    check_server_write(ctx)
    _check_role_name_free(guild_id, name)
    made = _done(
        lambda: discord_api.create_role(guild_id, payload, _asked_by(ctx)),
        "list_roles",
    )
    return {"created": _shown_role(made)}


def edit_role(ctx: Context, args: dict) -> dict:
    guild_id = _our_server(ctx)
    payload = _role_look(args)
    if "name" in args:
        payload["name"] = _name(args)
    if not payload:
        raise ToolRefused("Say what to change")
    role = _role(guild_id, args.get("role_id"))
    if role["id"] == guild_id or role.get("managed"):
        raise ToolRefused("That role belongs to Discord or to an app")
    if (
        "name" in payload
        and DiscordRole.objects.filter(role_id=int(role["id"])).exists()
    ):
        raise ToolRefused(
            "The site gives out that role and finds it by name. Rename it "
            "on the site."
        )
    if "name" in payload and (
        int(role.get("permissions") or 0) & EVERY_MEMBER_PERMISSIONS
    ):
        # The site links a new group to a role with its name.
        raise ToolRefused(
            "That role has rights beyond a member's. A person renames it on "
            "Discord."
        )
    check_server_write(ctx)
    if "name" in payload:
        _check_role_name_free(guild_id, payload["name"], role["id"])
    after = _done(
        lambda: discord_api.edit_role(
            guild_id, role["id"], payload, _asked_by(ctx)
        ),
        "list_roles",
    )
    return {"before": _shown_role(role), "after": _shown_role(after)}


# The tools ----------------------------------------------------------------


def _id(description: str) -> dict:
    return {"type": "string", "description": description}


def _permission_list(description: str) -> dict:
    return {
        "type": "array",
        "items": {"type": "string", "enum": list(PERMISSIONS)},
        "description": description,
    }


CHANNEL_SETTINGS = {
    "topic": {
        "type": "string",
        "maxLength": MAX_TOPIC,
        "description": "Text, announcement and forum channels.",
    },
    "age_restricted": {"type": "boolean"},
    "slowmode_seconds": {
        "type": "integer",
        "minimum": 0,
        "maximum": MAX_SLOWMODE,
    },
    "user_limit": {
        "type": "integer",
        "minimum": 0,
        "maximum": 99,
        "description": "Voice and stage channels. 0: no limit.",
    },
    "position": {
        "type": "integer",
        "minimum": 0,
        "maximum": 500,
        "description": "Its place in the list, 0 first.",
    },
}
ROLE_LOOK = {
    "color": {"type": "string", "description": "Hex, such as #b3261e."},
    "show_separately": {
        "type": "boolean",
        "description": "List its members apart from the others.",
    },
}
NAME = {"type": "string", "maxLength": MAX_NAME}

SERVER_TOOLS = [
    Tool(
        "get_channel_settings",
        "One channel or category of the main Minmatar Fleet server: its "
        "settings, and what each role or member may do there. Read it "
        "before changing one.",
        {"channel_id": _id("The channel or category.")},
        ["channel_id"],
        get_channel_settings,
    ),
    Tool(
        "create_channel",
        "Create a channel or category in the main Minmatar Fleet server. In "
        "a category it starts with the category's permissions. Outside one "
        "everyone sees it, unless private. No tool can delete it again: a "
        "person does that on Discord.",
        {
            "name": NAME,
            "kind": {"type": "string", "enum": list(KINDS)},
            "category_id": _id("The category to put it in."),
            "private": {
                "type": "boolean",
                "description": "Hide it from everyone, also from who the "
                "category lets in. Then let roles in "
                "with set_channel_permissions.",
            },
            **CHANNEL_SETTINGS,
        },
        ["name", "kind"],
        create_channel,
        is_write=True,
    ),
    Tool(
        "edit_channel",
        "Change a channel or category of the main Minmatar Fleet server: "
        "name, topic, category, place or limits. Only what you send "
        "changes. Its permissions stay, also when it moves to another "
        "category.",
        {
            "channel_id": _id("The channel or category."),
            "name": NAME,
            "category_id": _id("The category to move it to."),
            **CHANNEL_SETTINGS,
        },
        ["channel_id"],
        edit_channel,
        is_write=True,
        changes_existing=True,
    ),
    Tool(
        "set_channel_permissions",
        "Say what one role or member may do in a channel or category of the "
        "main Minmatar Fleet server. Rights you don't name stay as they "
        "are. Letting a role see a channel shows it everything written "
        "there, so tell the person who gets in and have them agree first. "
        "A category's channels with the same permissions change with it. "
        "Moderator rights are set by a person on Discord.",
        {
            "channel_id": _id("The channel or category."),
            "role_id": _id(
                "The role. For everyone: the server's own id. Or user_id."
            ),
            "user_id": _id("One member, instead of a role."),
            "allow": _permission_list("What they may do."),
            "deny": _permission_list("What they may not do."),
            "default": _permission_list(
                "What follows their roles again, neither allowed nor denied."
            ),
            "synced_too": {
                "type": "boolean",
                "description": "The person agreed that the channels that "
                "follow this category change too.",
            },
        },
        ["channel_id"],
        set_channel_permissions,
        is_write=True,
        changes_existing=True,
    ),
    Tool(
        "create_role",
        "Create a role in the main Minmatar Fleet server. It starts without "
        "any rights; let it into channels with set_channel_permissions. The "
        "site makes the roles of tribes and their groups itself.",
        {"name": NAME, **ROLE_LOOK},
        ["name"],
        create_role,
        is_write=True,
    ),
    Tool(
        "edit_role",
        "Change a role's name or look in the main Minmatar Fleet server. "
        "Its rights are set by a person on Discord.",
        {"role_id": _id("The role, from list_roles."), "name": NAME}
        | ROLE_LOOK,
        ["role_id"],
        edit_role,
        is_write=True,
        changes_existing=True,
    ),
]
