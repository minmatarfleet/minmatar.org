"""The Discord tools an agent may call, and the rules around them.

Reads reach every server the bot is in, except what `AgentDiscordReadBlock`
excludes. Writes here are three: send a message (text, embeds or both), add a
reaction, and close a #help ticket (`thread_tools.py` creates threads under
the same rules, `dm_tools.py` sends direct messages). They need a key that may write, writes
switched on, the per-key rate limits, and an `AgentDiscordPostTarget` for the
channel; the ticket threads under `settings.DISCORD_HELP_CHANNEL_ID` count as
one. A superuser's admin sign-in may post in any channel of a server that has
a post target, and can set up our own server's channels and roles
(`server_tools.py`). Messages never ping @everyone, @here or roles. There are
no tools for moderation, webhooks, invites or deletes, so the bot's other
rights (including Administrator on some servers) are out of reach.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable

from django.conf import settings as django_settings
from django.utils import timezone

from help_tickets.models import HelpTicket

from . import discord_api
from .discord_api import AgentDiscordError, snowflake
from .models import (
    AgentDiscordCall,
    AgentDiscordPostTarget,
    AgentDiscordReadBlock,
    AgentDiscordSettings,
    AgentKey,
)

ADMINISTRATOR = 0x8
THREAD_TYPES = {10, 11, 12}
MAX_MESSAGE_LENGTH = 2000
MAX_MENTIONS = 10
MAX_CLOSE_REASON = 500
# Discord's embed limits.
MAX_EMBEDS = 10
MAX_EMBED_FIELDS = 25
MAX_EMBED_TOTAL = 6000
EMBED_TEXT_LIMITS = {"title": 256, "description": 4096}


class ToolRefused(Exception):
    """The agent asked for something it may not do."""


@dataclass
class Context:
    key: AgentKey
    settings: AgentDiscordSettings
    guild_id: str = ""
    channel_id: str = ""
    _channels: dict = field(default_factory=dict)
    _targets: dict = field(default_factory=dict)

    def post_targets(self, guild_id: str) -> list:
        if guild_id not in self._targets:
            self._targets[guild_id] = list(
                AgentDiscordPostTarget.objects.filter(guild_id=guild_id)
            )
        return self._targets[guild_id]

    def channel(self, channel_id: str) -> dict:
        if channel_id not in self._channels:
            self._channels[channel_id] = discord_api.get(
                f"/channels/{channel_id}"
            )
        return self._channels[channel_id]


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    required: list
    handler: Callable
    is_write: bool = False
    # Changes something that is there, so an app asks the person first.
    changes_existing: bool = False

    def definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": self.properties,
                "required": self.required,
                "additionalProperties": False,
            },
            "annotations": {
                "readOnlyHint": not self.is_write,
                "destructiveHint": self.changes_existing,
                "openWorldHint": True,
            },
        }


# --- access checks -------------------------------------------------------


def is_blocked(guild_id: str, *channel_ids: str) -> bool:
    ids = [c for c in channel_ids if c]
    return (
        AgentDiscordReadBlock.objects.filter(guild_id=guild_id)
        .filter(channel_id__in=["", *ids])
        .exists()
    )


def check_guild(ctx: Context, guild_id) -> str:
    guild_id = snowflake(guild_id, "guild_id")
    if is_blocked(guild_id):
        raise ToolRefused("This server is blocked for agents")
    ctx.guild_id = guild_id
    return guild_id


def _lineage(ctx: Context, channel: dict) -> list[str]:
    """The channel, its parent, and for a thread the parent's category."""
    ids = [channel["id"], channel.get("parent_id") or ""]
    if channel.get("type") in THREAD_TYPES and channel.get("parent_id"):
        parent = ctx.channel(channel["parent_id"])
        ids.append(parent.get("parent_id") or "")
    return [i for i in ids if i]


def check_channel(ctx: Context, channel_id) -> dict:
    """The channel, when it is in a server and not blocked."""
    channel_id = snowflake(channel_id, "channel_id")
    channel = ctx.channel(channel_id)
    guild_id = channel.get("guild_id")
    if not guild_id:
        raise ToolRefused("Only server channels are available, not DMs")
    ctx.guild_id = guild_id
    ctx.channel_id = channel_id
    if is_blocked(guild_id, *_lineage(ctx, channel)):
        raise ToolRefused("This channel is blocked for agents")
    return channel


def is_help_thread(channel: dict) -> bool:
    """A ticket thread under #help (not #help itself, where the panel is)."""
    help_channel_id = str(django_settings.DISCORD_HELP_CHANNEL_ID or "")
    return bool(help_channel_id) and (
        channel.get("type") in THREAD_TYPES
        and channel.get("parent_id") == help_channel_id
    )


def is_admin_sign_in(ctx: Context) -> bool:
    """The key a superuser's own admin sign-in runs under (not a stored
    key): only superusers get one (`oauth.is_admin_user`)."""
    return ctx.key.grant_id is not None


def can_post(ctx: Context, channel: dict) -> bool:
    if is_help_thread(channel):
        return True
    targets = ctx.post_targets(channel.get("guild_id") or "")
    if targets and is_admin_sign_in(ctx):
        # A server with any post target is allowed for superusers: every
        # channel that isn't read-blocked (check_channel refuses those).
        return True
    for target in targets:
        if not target.channel_id or target.channel_id == channel["id"]:
            return True
        if (
            target.include_threads
            and channel.get("type") in THREAD_TYPES
            and target.channel_id == channel.get("parent_id")
        ):
            return True
    return False


def check_write(ctx: Context, channel: dict) -> None:
    _check_writes_allowed(ctx)
    if not can_post(ctx, channel):
        raise ToolRefused(
            "Posting here is not allowed. A Discord admin can add it under "
            "Agent access > post targets."
        )
    _check_write_rate(ctx)


def check_server_write(ctx: Context) -> None:
    """Setting up the server itself: a superuser's own sign-in only."""
    if not is_admin_sign_in(ctx):
        raise ToolRefused("Only a superuser's admin sign-in can do this")
    _check_writes_allowed(ctx)
    _check_write_rate(ctx)


def check_dm_write(ctx: Context) -> None:
    """A direct message: no channel or post target, a key with DM access."""
    _check_writes_allowed(ctx)
    if not ctx.key.can_send_dms:
        raise ToolRefused(
            "This key may not send direct messages. An admin turned them "
            "off for it (manage.py agent_key dms <prefix> turns them on)."
        )
    _check_write_rate(ctx)


def _check_writes_allowed(ctx: Context) -> None:
    if not ctx.key.can_write:
        raise ToolRefused("This key is read-only")
    if not ctx.settings.writes_enabled:
        raise ToolRefused("Agent writes are switched off")


def _check_write_rate(ctx: Context) -> None:
    now = timezone.now()
    writes = AgentDiscordCall.objects.filter(
        key=ctx.key, is_write=True, ok=True
    )
    if (
        writes.filter(created_at__gte=now - timedelta(minutes=1)).count()
        >= ctx.settings.writes_per_minute
    ):
        raise ToolRefused("Write rate limit (per minute); wait and retry")
    if (
        writes.filter(created_at__gte=now - timedelta(days=1)).count()
        >= ctx.settings.writes_per_day
    ):
        raise ToolRefused("Daily write limit reached for this key")


# --- shaping responses -----------------------------------------------------


def _limit(args: dict, default: int, maximum: int) -> int:
    try:
        value = int(args.get("limit", default))
    except (TypeError, ValueError) as e:
        raise ToolRefused("limit must be a number") from e
    return max(1, min(value, maximum))


def _user(user: dict | None) -> dict | None:
    if not user:
        return None
    return {
        "id": user.get("id"),
        "username": user.get("username"),
        "display_name": user.get("global_name"),
        "bot": bool(user.get("bot")),
    }


def _channel(channel: dict, ctx: Context) -> dict:
    out = {
        "id": channel.get("id"),
        "guild_id": channel.get("guild_id"),
        "name": channel.get("name"),
        "type": channel.get("type"),
        "parent_id": channel.get("parent_id"),
        "topic": channel.get("topic"),
        "can_post": can_post(ctx, channel),
    }
    meta = channel.get("thread_metadata")
    if meta:
        out["archived"] = meta.get("archived")
        out["locked"] = meta.get("locked")
        out["message_count"] = channel.get("message_count")
    return out


def _attachments(message: dict) -> list:
    return [
        {
            "id": a.get("id"),
            "filename": a.get("filename"),
            "content_type": a.get("content_type"),
            "size": a.get("size"),
            "url": a.get("url"),
        }
        for a in message.get("attachments") or []
    ]


def _message(message: dict) -> dict:
    reference = message.get("message_reference") or {}
    return {
        "id": message.get("id"),
        "channel_id": message.get("channel_id"),
        "author": _user(message.get("author")),
        "content": message.get("content"),
        "timestamp": message.get("timestamp"),
        "edited_timestamp": message.get("edited_timestamp"),
        "reply_to": reference.get("message_id"),
        "thread_id": (message.get("thread") or {}).get("id"),
        "mention_ids": [u.get("id") for u in message.get("mentions") or []],
        "attachments": _attachments(message),
        "embeds": [
            {
                "title": e.get("title"),
                "description": (e.get("description") or "")[:1000],
                "url": e.get("url"),
            }
            for e in message.get("embeds") or []
        ],
        "reactions": [
            {
                "emoji": (r.get("emoji") or {}).get("name"),
                "count": r.get("count"),
            }
            for r in message.get("reactions") or []
        ],
    }


def _member(member: dict) -> dict:
    return {
        "user": _user(member.get("user")),
        "nick": member.get("nick"),
        "role_ids": member.get("roles") or [],
        "joined_at": member.get("joined_at"),
    }


def _visible_threads(ctx: Context, guild_id: str, threads: list) -> list:
    blocks = set(
        AgentDiscordReadBlock.objects.filter(guild_id=guild_id).values_list(
            "channel_id", flat=True
        )
    )
    if not blocks:
        return [_channel(t, ctx) for t in threads]
    visible = []
    for t in threads:
        parent_id = t.get("parent_id")
        if t.get("id") in blocks or parent_id in blocks:
            continue
        # A block on the category holds for the threads of its channels.
        if parent_id and ctx.channel(parent_id).get("parent_id") in blocks:
            continue
        visible.append(_channel(t, ctx))
    return visible


# --- read tools --------------------------------------------------------------


def list_servers(ctx: Context, args: dict) -> dict:
    guilds = discord_api.get("/users/@me/guilds", {"limit": 200}) or []
    blocked = set(
        AgentDiscordReadBlock.objects.filter(channel_id="").values_list(
            "guild_id", flat=True
        )
    )
    postable = set(
        AgentDiscordPostTarget.objects.values_list("guild_id", flat=True)
    )
    return {
        "servers": [
            {
                "id": g["id"],
                "name": g.get("name"),
                "bot_is_admin": bool(
                    int(g.get("permissions") or 0) & ADMINISTRATOR
                ),
                "has_post_targets": g["id"] in postable,
            }
            for g in guilds
            if g["id"] not in blocked
        ]
    }


def list_channels(ctx: Context, args: dict) -> dict:
    guild_id = check_guild(ctx, args.get("guild_id"))
    channels = discord_api.get(f"/guilds/{guild_id}/channels") or []
    blocks = set(
        AgentDiscordReadBlock.objects.filter(guild_id=guild_id).values_list(
            "channel_id", flat=True
        )
    )
    visible = []
    for channel in channels:
        channel.setdefault("guild_id", guild_id)
        if channel["id"] in blocks or channel.get("parent_id") in blocks:
            continue
        visible.append(_channel(channel, ctx))
    return {"channels": visible}


def get_channel_info(ctx: Context, args: dict) -> dict:
    return _channel(check_channel(ctx, args.get("channel_id")), ctx)


def list_active_threads(ctx: Context, args: dict) -> dict:
    guild_id = check_guild(ctx, args.get("guild_id"))
    data = discord_api.get(f"/guilds/{guild_id}/threads/active") or {}
    return {
        "threads": _visible_threads(ctx, guild_id, data.get("threads", []))
    }


def list_archived_threads(ctx: Context, args: dict) -> dict:
    channel = check_channel(ctx, args.get("channel_id"))
    kind = "private" if args.get("private") else "public"
    params = {"limit": _limit(args, 25, 50)}
    if args.get("before"):
        params["before"] = str(args["before"])
    data = (
        discord_api.get(
            f"/channels/{channel['id']}/threads/archived/{kind}", params
        )
        or {}
    )
    return {
        "threads": _visible_threads(
            ctx, channel["guild_id"], data.get("threads", [])
        ),
        "has_more": bool(data.get("has_more")),
    }


def read_messages(ctx: Context, args: dict) -> dict:
    channel = check_channel(ctx, args.get("channel_id"))
    params = {"limit": _limit(args, 50, 100)}
    anchors = [a for a in ("before", "after", "around") if args.get(a)]
    if len(anchors) > 1:
        raise ToolRefused("Use only one of before, after, around")
    for anchor in anchors:
        params[anchor] = snowflake(args[anchor], anchor)
    messages = (
        discord_api.get(f"/channels/{channel['id']}/messages", params) or []
    )
    return {"messages": [_message(m) for m in messages]}


def get_message(ctx: Context, args: dict) -> dict:
    channel = check_channel(ctx, args.get("channel_id"))
    message_id = snowflake(args.get("message_id"), "message_id")
    return _message(
        discord_api.get(f"/channels/{channel['id']}/messages/{message_id}")
    )


def get_attachment(ctx: Context, args: dict) -> dict:
    message = get_message(ctx, args)
    return {"message_id": message["id"], "attachments": message["attachments"]}


def search_members(ctx: Context, args: dict) -> dict:
    guild_id = check_guild(ctx, args.get("guild_id"))
    query = str(args.get("query") or "").strip()
    if not query:
        raise ToolRefused("query is required")
    members = discord_api.get(
        f"/guilds/{guild_id}/members/search",
        {"query": query[:100], "limit": _limit(args, 10, 25)},
    )
    return {"members": [_member(m) for m in members or []]}


def get_member(ctx: Context, args: dict) -> dict:
    guild_id = check_guild(ctx, args.get("guild_id"))
    user_id = snowflake(args.get("user_id"), "user_id")
    return _member(discord_api.get(f"/guilds/{guild_id}/members/{user_id}"))


def list_roles(ctx: Context, args: dict) -> dict:
    guild_id = check_guild(ctx, args.get("guild_id"))
    roles = discord_api.get(f"/guilds/{guild_id}/roles") or []
    return {
        "roles": [
            {
                "id": r.get("id"),
                "name": r.get("name"),
                "position": r.get("position"),
                "is_admin": bool(
                    int(r.get("permissions") or 0) & ADMINISTRATOR
                ),
                "managed": bool(r.get("managed")),
            }
            for r in roles
        ]
    }


# --- write tools -----------------------------------------------------------


def _text(value, name: str, limit: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ToolRefused(f"{name} must be text")
    if required and not value.strip():
        raise ToolRefused(f"{name} is required")
    if len(value) > limit:
        raise ToolRefused(f"{name} is over {limit} characters")
    return value


def _url(value, name: str) -> str:
    url = _text(value, name, 2048).strip()
    if not url.startswith(("https://", "http://")):
        raise ToolRefused(f"{name} must be an http(s) link")
    return url


def _color(value, at: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolRefused(f"{at}.color must be a number like 0xB33A3A")
    if not 0 <= value <= 0xFFFFFF:
        raise ToolRefused(f"{at}.color must be 0 to 16777215 (0xFFFFFF)")
    return value


def _timestamp(value, at: str) -> str:
    stamp = _text(value, f"{at}.timestamp", 40)
    try:
        datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError as e:
        raise ToolRefused(f"{at}.timestamp must be ISO 8601") from e
    return stamp


def _byline(part, at: str, key: str, text_key: str, limit: int) -> dict:
    """An embed's author (name) or footer (text), with optional links."""
    if not isinstance(part, dict):
        raise ToolRefused(f"{at}.{key} must be an object")
    out = {
        text_key: _text(
            part.get(text_key), f"{at}.{key}.{text_key}", limit, True
        )
    }
    if part.get("icon_url"):
        out["icon_url"] = _url(part["icon_url"], f"{at}.{key}.icon_url")
    if key == "author" and part.get("url"):
        out["url"] = _url(part["url"], f"{at}.author.url")
    return out


def _flag(value, name: str) -> bool:
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ToolRefused(f"{name} must be true or false")
    return value


def _fields(fields, at: str) -> list:
    if not isinstance(fields, list) or len(fields) > MAX_EMBED_FIELDS:
        raise ToolRefused(
            f"{at}.fields must be a list of at most {MAX_EMBED_FIELDS}"
        )
    out = []
    for i, item in enumerate(fields):
        name = f"{at}.fields[{i}]"
        if not isinstance(item, dict):
            raise ToolRefused(f"{name} must be an object")
        out.append(
            {
                "name": _text(item.get("name"), f"{name}.name", 256, True),
                "value": _text(item.get("value"), f"{name}.value", 1024, True),
                "inline": _flag(item.get("inline"), f"{name}.inline"),
            }
        )
    return out


EMBED_BODY = {"title", "description", "fields", "image", "thumbnail"}
EMBED_BODY |= {"author", "footer"}


def _embed_size(embed: dict) -> int:
    """The characters Discord counts toward its 6000 for all embeds."""
    return (
        len(embed.get("title", ""))
        + len(embed.get("description", ""))
        + len(embed.get("author", {}).get("name", ""))
        + len(embed.get("footer", {}).get("text", ""))
        + sum(
            len(f["name"]) + len(f["value"]) for f in embed.get("fields", [])
        )
    )


def _embed(raw, n: int) -> dict:
    """One embed for Discord, checked against Discord's limits."""
    at = f"embeds[{n}]"
    if not isinstance(raw, dict):
        raise ToolRefused(f"{at} must be an object")
    embed = {
        key: _text(raw[key], f"{at}.{key}", limit)
        for key, limit in EMBED_TEXT_LIMITS.items()
        if raw.get(key)
    }
    if raw.get("url"):
        embed["url"] = _url(raw["url"], f"{at}.url")
    if raw.get("color") is not None:
        embed["color"] = _color(raw["color"], at)
    if raw.get("timestamp"):
        embed["timestamp"] = _timestamp(raw["timestamp"], at)
    if raw.get("author") is not None:
        embed["author"] = _byline(raw["author"], at, "author", "name", 256)
    if raw.get("footer") is not None:
        embed["footer"] = _byline(raw["footer"], at, "footer", "text", 2048)
    for key in ("image", "thumbnail"):
        if raw.get(key):
            embed[key] = {"url": _url(raw[key], f"{at}.{key}")}
    if raw.get("fields"):
        embed["fields"] = _fields(raw["fields"], at)
    if not set(embed) & EMBED_BODY:
        raise ToolRefused(f"{at} is empty: give it a title or description")
    return embed


def _embeds(raw) -> list:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_EMBEDS:
        raise ToolRefused(f"embeds must be a list of at most {MAX_EMBEDS}")
    embeds, total = [], 0
    for n, item in enumerate(raw):
        embed = _embed(item, n)
        embeds.append(embed)
        total += _embed_size(embed)
    if total > MAX_EMBED_TOTAL:
        raise ToolRefused(
            f"The embeds' text is over {MAX_EMBED_TOTAL} characters in all"
        )
    return embeds


def send_message(ctx: Context, args: dict) -> dict:
    channel = check_channel(ctx, args.get("channel_id"))
    content = str(args.get("content") or "")
    embeds = _embeds(args.get("embeds"))
    if not content.strip() and not embeds:
        raise ToolRefused("content or embeds is required")
    if len(content) > MAX_MESSAGE_LENGTH:
        raise ToolRefused(f"content is over {MAX_MESSAGE_LENGTH} characters")
    mention_ids = [
        snowflake(u, "mention_user_ids")
        for u in (args.get("mention_user_ids") or [])
    ]
    if len(mention_ids) > MAX_MENTIONS:
        raise ToolRefused(f"At most {MAX_MENTIONS} users can be mentioned")
    check_write(ctx, channel)
    payload = {
        "content": content,
        "embeds": embeds,
        # Never @everyone, @here or roles; only the users named here ping.
        "allowed_mentions": {
            "parse": [],
            "users": mention_ids,
            "replied_user": False,
        },
    }
    if args.get("reply_to_message_id"):
        payload["message_reference"] = {
            "message_id": snowflake(
                args["reply_to_message_id"], "reply_to_message_id"
            ),
            "fail_if_not_exists": False,
        }
    message = discord_api.post_message(channel["id"], payload)
    return {
        "id": message.get("id"),
        "channel_id": message.get("channel_id"),
        "url": (
            "https://discord.com/channels/"
            f"{channel['guild_id']}/{channel['id']}/{message.get('id')}"
        ),
    }


def add_reaction(ctx: Context, args: dict) -> dict:
    channel = check_channel(ctx, args.get("channel_id"))
    message_id = snowflake(args.get("message_id"), "message_id")
    emoji = str(args.get("emoji") or "").strip()
    if not emoji or len(emoji) > 64:
        raise ToolRefused("emoji must be a unicode emoji or name:id")
    check_write(ctx, channel)
    discord_api.put_reaction(channel["id"], message_id, emoji)
    return {"ok": True}


def close_help_ticket(ctx: Context, args: dict) -> dict:
    channel = check_channel(ctx, args.get("channel_id"))
    if not is_help_thread(channel):
        raise ToolRefused("Only ticket threads under #help can be closed")
    reason = str(args.get("reason") or "").strip()
    if len(reason) > MAX_CLOSE_REASON:
        raise ToolRefused(f"reason is over {MAX_CLOSE_REASON} characters")
    meta = channel.get("thread_metadata") or {}
    if meta.get("archived") and meta.get("locked"):
        raise ToolRefused("This ticket is already closed")
    check_write(ctx, channel)
    # Posting in an archived thread reopens it, so the notice goes first.
    notice = discord_api.post_message(
        channel["id"],
        {
            "content": (
                "🔒 Ticket closed. "
                f"**Reason:** {reason or 'No reason specified'}"
            ),
            "allowed_mentions": {"parse": []},
        },
    )
    discord_api.close_thread(channel["id"])
    ticket = HelpTicket.objects.filter(thread_id=int(channel["id"])).first()
    if ticket and ticket.status != HelpTicket.STATUS_CLOSED:
        ticket.mark_closed(
            closed_by_discord_id=None,
            closed_by=ctx.key.created_by,
            close_reason=f"[agent: {ctx.key.name}] {reason}".strip(),
        )
    return {
        "thread_id": channel["id"],
        "closed": True,
        "ticket_id": ticket.id if ticket else None,
        "notice_message_id": (notice or {}).get("id"),
    }


# --- registry ----------------------------------------------------------------

_ID = {"type": "string", "description": "A Discord id (snowflake)."}
_LIMIT = {"type": "integer", "minimum": 1}
_URL = {"type": "string", "description": "An http(s) link."}
_EMBED = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "maxLength": 256},
        "description": {"type": "string", "maxLength": 4096},
        "url": {**_URL, "description": "Where the title links to."},
        "color": {
            "type": "integer",
            "minimum": 0,
            "maximum": 0xFFFFFF,
            "description": "The side bar's colour, e.g. 11745850 (0xB33A3A).",
        },
        "timestamp": {"type": "string", "description": "ISO 8601."},
        "author": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "maxLength": 256},
                "url": _URL,
                "icon_url": _URL,
            },
            "required": ["name"],
            "additionalProperties": False,
        },
        "footer": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "maxLength": 2048},
                "icon_url": _URL,
            },
            "required": ["text"],
            "additionalProperties": False,
        },
        "image": {**_URL, "description": "A large image's link."},
        "thumbnail": {**_URL, "description": "A small image's link."},
        "fields": {
            "type": "array",
            "maxItems": MAX_EMBED_FIELDS,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "maxLength": 256},
                    "value": {"type": "string", "maxLength": 1024},
                    "inline": {"type": "boolean"},
                },
                "required": ["name", "value"],
                "additionalProperties": False,
            },
        },
    },
    "additionalProperties": False,
}

TOOLS = [
    Tool(
        "list_servers",
        "List the Discord servers the bot is in, with whether the bot is an "
        "administrator there and whether any channel allows agent posts.",
        {},
        [],
        list_servers,
    ),
    Tool(
        "list_channels",
        "List a server's channels and categories (not threads).",
        {"guild_id": _ID},
        ["guild_id"],
        list_channels,
    ),
    Tool(
        "get_channel_info",
        "Details of one channel or thread, including its server, parent, "
        "whether it is archived, and whether the agent may post there.",
        {"channel_id": _ID},
        ["channel_id"],
        get_channel_info,
    ),
    Tool(
        "list_active_threads",
        "List a server's active (unarchived) threads.",
        {"guild_id": _ID},
        ["guild_id"],
        list_active_threads,
    ),
    Tool(
        "list_archived_threads",
        "List archived threads under a channel, newest first.",
        {
            "channel_id": _ID,
            "private": {
                "type": "boolean",
                "description": "Private threads instead of public ones.",
            },
            "limit": {**_LIMIT, "maximum": 50},
            "before": {
                "type": "string",
                "description": "ISO timestamp: threads archived before it.",
            },
        },
        ["channel_id"],
        list_archived_threads,
    ),
    Tool(
        "read_messages",
        "Read messages in a channel or thread, newest first (up to 100). "
        "Page with before/after/around a message id.",
        {
            "channel_id": _ID,
            "limit": {**_LIMIT, "maximum": 100},
            "before": _ID,
            "after": _ID,
            "around": _ID,
        },
        ["channel_id"],
        read_messages,
    ),
    Tool(
        "get_message",
        "Read one message.",
        {"channel_id": _ID, "message_id": _ID},
        ["channel_id", "message_id"],
        get_message,
    ),
    Tool(
        "get_attachment",
        "A message's attachments with fresh download URLs (screenshots, "
        "logs). Discord's URLs expire, so fetch them right away.",
        {"channel_id": _ID, "message_id": _ID},
        ["channel_id", "message_id"],
        get_attachment,
    ),
    Tool(
        "search_members",
        "Find server members whose username or nickname starts with query.",
        {
            "guild_id": _ID,
            "query": {"type": "string"},
            "limit": {**_LIMIT, "maximum": 25},
        },
        ["guild_id", "query"],
        search_members,
    ),
    Tool(
        "get_member",
        "One server member: nickname, role ids, join date.",
        {"guild_id": _ID, "user_id": _ID},
        ["guild_id", "user_id"],
        get_member,
    ),
    Tool(
        "list_roles",
        "List a server's roles.",
        {"guild_id": _ID},
        ["guild_id"],
        list_roles,
    ),
    Tool(
        "send_message",
        "Post a message as the bot, in a channel or thread that allows "
        "agent posts (see get_channel_info's can_post; a superuser's admin "
        "sign-in can post in every channel of a server with a post target). "
        "It never pings @everyone, @here or roles; users ping only when "
        "listed in mention_user_ids. Text up to 2000 characters, embeds "
        "(up to 10, Discord's limits), or both.",
        {
            "channel_id": _ID,
            "content": {"type": "string", "maxLength": MAX_MESSAGE_LENGTH},
            "embeds": {
                "type": "array",
                "maxItems": MAX_EMBEDS,
                "items": _EMBED,
            },
            "reply_to_message_id": _ID,
            "mention_user_ids": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": MAX_MENTIONS,
            },
        },
        ["channel_id"],
        send_message,
        is_write=True,
    ),
    Tool(
        "add_reaction",
        "React to a message as the bot, where agent posts are allowed.",
        {
            "channel_id": _ID,
            "message_id": _ID,
            "emoji": {
                "type": "string",
                "description": "A unicode emoji, or name:id for a custom one.",
            },
        },
        ["channel_id", "message_id", "emoji"],
        add_reaction,
        is_write=True,
    ),
    Tool(
        "close_help_ticket",
        "Close a #help ticket thread: post a closing notice with the "
        "reason, then archive and lock the thread and mark the ticket "
        "closed, as the ticket's Close button does. Only for threads "
        "under #help.",
        {
            "channel_id": {
                **_ID,
                "description": "The ticket thread's id (a snowflake).",
            },
            "reason": {
                "type": "string",
                "maxLength": MAX_CLOSE_REASON,
                "description": "Why it is closed; shown in the thread.",
            },
        },
        ["channel_id"],
        close_help_ticket,
        is_write=True,
    ),
]

TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}

__all__ = ["AgentDiscordError", "Context", "TOOLS", "TOOLS_BY_NAME"]
