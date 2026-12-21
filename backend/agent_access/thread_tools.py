"""Creating threads for the Discord MCP.

`create_thread` opens a thread under a channel the agent may post in, private
unless asked otherwise, adds the people named, and posts an opening message.
The rules are `send_message`'s (`tools.check_write`: a key that may write,
writes switched on, the rate limits, a post target for the channel), and a
target with *include threads* off refuses it.

Once Discord has made the thread, the call answers with it whatever happens
next: who couldn't be added and whether the message failed are in the result.
An error there would make the agent try again and open a second thread.
"""

from __future__ import annotations

from . import discord_api
from .discord_api import AgentDiscordError, snowflake
from .tools import (
    MAX_MESSAGE_LENGTH,
    Context,
    Tool,
    ToolRefused,
    can_post,
    check_channel,
    check_write,
)

TEXT_CHANNEL = 0
ANNOUNCEMENT_CHANNEL = 5
ANNOUNCEMENT_THREAD = 10
PUBLIC_THREAD = 11
PRIVATE_THREAD = 12
MAX_THREAD_NAME = 100  # Discord's limit
MAX_THREAD_MEMBERS = 10
# A week, the longest Discord allows: an introduction can wait on a reply.
AUTO_ARCHIVE_MINUTES = 10080


def _thread_type(channel: dict, private: bool) -> int:
    """The type of thread this channel can hold, or a refusal."""
    kind = channel.get("type")
    if kind == TEXT_CHANNEL:
        return PRIVATE_THREAD if private else PUBLIC_THREAD
    if kind == ANNOUNCEMENT_CHANNEL:
        if private:
            raise ToolRefused(
                "Announcement channels can't hold private threads; use a "
                "text channel"
            )
        return ANNOUNCEMENT_THREAD
    raise ToolRefused(
        "Threads can only be created in a text or announcement channel"
    )


def _member_ids(value) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ToolRefused("member_user_ids must be a list of Discord ids")
    ids = list(dict.fromkeys(snowflake(u, "member_user_ids") for u in value))
    if len(ids) > MAX_THREAD_MEMBERS:
        raise ToolRefused(
            f"At most {MAX_THREAD_MEMBERS} people can be added at once"
        )
    return ids


def _thread_text(args: dict, name: str, limit: int) -> str:
    value = args.get(name)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ToolRefused(f"{name} must be text")
    value = value.strip()
    if len(value) > limit:
        raise ToolRefused(f"{name} is over {limit} characters")
    return value


def _add_members(thread_id: str, user_ids: list[str]) -> tuple[list, list]:
    """Who was added, and who wasn't with the reason."""
    added, not_added = [], []
    stopped = ""
    for user_id in user_ids:
        if not stopped:
            try:
                discord_api.add_thread_member(thread_id, user_id)
                added.append(user_id)
                continue
            except AgentDiscordError as e:
                reason = str(e)
                if e.status in (403, 404):
                    reason = "Not in the server, or can't see the channel"
                elif e.status in (None, 429):
                    # Discord is down or limiting us: asking for the rest
                    # would only hold the web request.
                    stopped = reason
        not_added.append({"user_id": user_id, "reason": stopped or reason})
    return added, not_added


def create_thread(ctx: Context, args: dict) -> dict:
    channel = check_channel(ctx, args.get("channel_id"))
    name = _thread_text(args, "name", MAX_THREAD_NAME)
    if not name:
        raise ToolRefused("name is required")
    content = _thread_text(args, "content", MAX_MESSAGE_LENGTH)
    private = args.get("private", True)
    if not isinstance(private, bool):
        raise ToolRefused("private must be true or false")
    member_ids = _member_ids(args.get("member_user_ids"))
    if private and not member_ids:
        raise ToolRefused(
            "member_user_ids is required for a private thread: nobody else "
            "could see it"
        )
    thread_type = _thread_type(channel, private)
    check_write(ctx, channel)
    as_thread = {
        "id": "",
        "guild_id": channel["guild_id"],
        "type": thread_type,
        "parent_id": channel["id"],
    }
    if not can_post(ctx, as_thread):
        raise ToolRefused(
            "Threads under this channel are not allowed. A Discord admin can "
            "turn on include threads for its post target."
        )

    payload = {
        "name": name,
        "type": thread_type,
        "auto_archive_duration": AUTO_ARCHIVE_MINUTES,
    }
    if private:
        # Only moderators add more people.
        payload["invitable"] = False
    try:
        thread = discord_api.create_thread(channel["id"], payload)
    except AgentDiscordError as e:
        if e.status != 403:
            raise
        kind = "Private" if private else "Public"
        raise ToolRefused(
            f"The bot needs the Create {kind} Threads permission in this "
            "channel"
        ) from e

    thread_id = thread["id"]
    added, not_added = _add_members(thread_id, member_ids)
    result = {
        "thread_id": thread_id,
        "name": thread.get("name") or name,
        "private": private,
        "url": f"https://discord.com/channels/{channel['guild_id']}/{thread_id}",
        "added_user_ids": added,
        "not_added": not_added,
        "message_id": None,
    }
    if content:
        try:
            message = discord_api.post_message(
                thread_id,
                {
                    "content": content,
                    # Only the people added can be pinged.
                    "allowed_mentions": {"parse": [], "users": added},
                },
            )
            result["message_id"] = message.get("id")
        except AgentDiscordError as e:
            result["message_error"] = str(e)
    return result


_ID = {"type": "string", "description": "A Discord id (snowflake)."}

THREAD_TOOLS = [
    Tool(
        "create_thread",
        "Create a thread as the bot under a text or announcement channel "
        "that allows agent posts (see get_channel_info's can_post), add "
        "people to it and post an opening message. Private unless private "
        "is false: only the people added and the server's moderators see "
        "it, and only moderators can add more people. Each call needs a "
        "person's approval. Everyone named must be in the server and able "
        "to see the channel; name the person you act for too if they should "
        "be in it. The result lists not_added with why, and message_error "
        "if the opening message failed: the thread exists then, so don't "
        "create it again. Post more in it with send_message.",
        {
            "channel_id": {
                **_ID,
                "description": "The parent channel's id (a snowflake).",
            },
            "name": {"type": "string", "maxLength": MAX_THREAD_NAME},
            "private": {"type": "boolean", "description": "Default true."},
            "member_user_ids": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": MAX_THREAD_MEMBERS,
                "description": (
                    "Discord ids to add. Required for a private thread."
                ),
            },
            "content": {
                "type": "string",
                "maxLength": MAX_MESSAGE_LENGTH,
                "description": (
                    "The opening message. <@id> pings only people added."
                ),
            },
        },
        ["channel_id", "name"],
        create_thread,
        is_write=True,
    ),
]
