"""Client wrapper for interacting with Discord API"""

import json
import logging
from urllib.parse import quote

import requests
from backoff import expo, on_exception
from django.conf import settings
from ratelimit import RateLimitException, limits
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from app.errors import create_error_id

from .core import DISCORD_NICKNAME_MAX_LENGTH

logger = logging.getLogger(__name__)


def _quote_all(value) -> str:
    """URL-encode every reserved character, "/" included."""
    return quote(value, safe="")


GUILD_ID = settings.DISCORD_GUILD_ID
BASE_URL = "https://discord.com/api/v9"
# Discord's largest page of guild members.
MEMBER_PAGE = 1000

# One rule for text a message is built from, which can hold text a pilot
# wrote (an application, a post title, an order note): it may ping the people
# it names, never @everyone, @here or a role. A message that pings a role on
# purpose says which one with `mention_only_roles`, or sets its own
# allowed_mentions. This is also what a payload without allowed_mentions gets.
TEXT_ALLOWED_MENTIONS = {"parse": ["users"]}


def mention_only_roles(*role_ids) -> dict:
    """allowed_mentions: users, plus exactly these roles (nothing parsed)."""
    roles = sorted({str(role_id) for role_id in role_ids if role_id})
    return {"parse": ["users"], "roles": roles}


def with_default_mentions(payload: dict) -> dict:
    """The payload, with the safe default when it sets no allowed_mentions."""
    if "allowed_mentions" in payload:
        return payload
    return {**payload, "allowed_mentions": TEXT_ALLOWED_MENTIONS}


def _with_attachments(payload: dict, files) -> dict:
    """The payload naming exactly these uploads as its attachments."""
    return {
        **with_default_mentions(payload),
        "attachments": [
            {"id": index, "filename": name}
            for index, (name, _, _) in enumerate(files)
        ],
    }


def _multipart(body: dict, files) -> dict:
    """requests keywords for a body, multipart only when it has files."""
    if not files:
        return {"json": body}
    return {
        "data": {"payload_json": json.dumps(body)},
        "files": {f"files[{index}]": file for index, file in enumerate(files)},
    }


# Default giveup_log_level is ERROR and creates Sentry issues (CELERY-JT).
_DISCORD_RATE_LIMIT_RETRY = {
    "max_tries": 8,
    "giveup_log_level": logging.WARNING,
}


retry_strategy = Retry(
    total=5,
    status_forcelist=[429, 500, 502, 503, 504],
    backoff_factor=1,
)

s = requests.Session()
s.mount("https://", HTTPAdapter(max_retries=retry_strategy))


class DiscordError(Exception):
    """An error calling the Discord API"""

    status_code: int
    description: str
    code: str
    id: str

    @classmethod
    def for_response(
        cls, description: str, code: str, response: requests.Response
    ):
        e = cls(description)
        e.description = description
        e.status_code = response.status_code
        e.code = code
        e.id = create_error_id()
        return e

    @property
    def log_level(self) -> int:
        """400 is a used or expired OAuth code (double-click, refresh,
        link prefetch): the pilot just retries. Anything else (401 bad
        client secret, 5xx) is a fault."""
        if getattr(self, "status_code", None) == 400:
            return logging.WARNING
        return logging.ERROR


def _assert_discord_http_allowed() -> None:
    """
    Block live Discord HTTP during Django unit tests unless explicitly enabled.

    settings_test sets TESTING=True and blank credentials. Live verification
    uses app.settings (TESTING false) or ALLOW_LIVE_DISCORD_IN_TESTS=True.
    """
    if not getattr(settings, "TESTING", False):
        return
    if getattr(settings, "ALLOW_LIVE_DISCORD_IN_TESTS", False):
        return
    raise RuntimeError(
        "Refusing live Discord HTTP during unit tests. Mock "
        "discord.signals.discord / DiscordClient, or set "
        "ALLOW_LIVE_DISCORD_IN_TESTS=True only for intentional live runs."
    )


def _raise_discord_rate_limit(response: requests.Response) -> None:
    """Raise RateLimitException with Discord Retry-After for backoff retries."""
    raw = response.headers.get("Retry-After", "1")
    try:
        period_remaining = float(raw)
    except (TypeError, ValueError):
        period_remaining = 1.0
    raise RateLimitException("Discord API rate limited", period_remaining)


class DiscordBaseClient:
    """Base Discord API Client"""

    def __init__(self, guild_id: int | str | None = None):
        self.access_token = settings.DISCORD_BOT_TOKEN
        self.guild_id = GUILD_ID if guild_id is None else guild_id
        self.session = s

    @limits(calls=5, period=1)
    def check_ratelimit(self):
        pass

    @on_exception(expo, RateLimitException, **_DISCORD_RATE_LIMIT_RETRY)
    def post(self, *args, **kwargs):
        """Post a resource using REST API"""
        _assert_discord_http_allowed()
        self.check_ratelimit()
        logger.info("POST %s", args)
        response = self.session.post(
            *args,
            **kwargs,
            headers={"Authorization": f"Bot {self.access_token}"},
            timeout=10,
        )
        if response.status_code == 429:
            _raise_discord_rate_limit(response)
        if response.status_code == 400:
            logger.error(response.json())
        response.raise_for_status()
        return response

    @on_exception(expo, RateLimitException, **_DISCORD_RATE_LIMIT_RETRY)
    def put(self, *args, **kwargs):
        """Put a resource using REST API"""
        _assert_discord_http_allowed()
        self.check_ratelimit()
        logger.info("PUT %s", args)
        response = self.session.put(
            *args,
            **kwargs,
            headers={"Authorization": f"Bot {self.access_token}"},
            timeout=10,
        )
        if response.status_code == 429:
            _raise_discord_rate_limit(response)
        response.raise_for_status()
        return response

    @on_exception(expo, RateLimitException, **_DISCORD_RATE_LIMIT_RETRY)
    def patch(self, *args, **kwargs):
        """Patch a resource using REST API"""
        _assert_discord_http_allowed()
        self.check_ratelimit()
        logger.info("PATCH %s", args)
        headers = {
            **(kwargs.pop("headers", None) or {}),
            "Authorization": f"Bot {self.access_token}",
        }
        response = self.session.patch(
            *args,
            **kwargs,
            headers=headers,
            timeout=10,
        )
        if response.status_code == 429:
            _raise_discord_rate_limit(response)
        response.raise_for_status()
        return response

    @on_exception(expo, RateLimitException, **_DISCORD_RATE_LIMIT_RETRY)
    def get(self, *args, **kwargs):
        """Get a resource using REST API"""
        _assert_discord_http_allowed()
        self.check_ratelimit()
        logger.info("GET %s", args)
        response = self.session.get(
            *args,
            **kwargs,
            headers={"Authorization": f"Bot {self.access_token}"},
            timeout=10,
        )
        if response.status_code == 429:
            _raise_discord_rate_limit(response)
        response.raise_for_status()
        return response.json()

    @on_exception(expo, RateLimitException, **_DISCORD_RATE_LIMIT_RETRY)
    def delete(self, *args, **kwargs):
        """Delete a resource using REST API"""
        _assert_discord_http_allowed()
        self.check_ratelimit()
        headers = {
            **(kwargs.pop("headers", None) or {}),
            "Authorization": f"Bot {self.access_token}",
        }
        response = self.session.delete(
            *args,
            **kwargs,
            headers=headers,
            timeout=10,
        )
        if response.status_code == 429:
            _raise_discord_rate_limit(response)
        if response.status_code == 404:
            # Don't throw exception for failing to delete if it doesn't exist
            return response
        response.raise_for_status()
        return response


# Discord channel type of a private thread.
PRIVATE_THREAD = 12

DISCORD_OAUTH_SCOPES = "identify guilds.join"
DISCORD_OAUTH_SCOPES_URL = "identify%20guilds.join"


def discord_authorize_url(
    client_id: str, redirect_uri: str, state: str | None = None
) -> str:
    """Discord OAuth authorize URL for site login (identify + guilds.join)."""
    url = (
        "https://discord.com/api/oauth2/authorize"
        f"?client_id={client_id}"
        f"&redirect_uri={_quote_all(redirect_uri)}"
        f"&response_type=code&scope={DISCORD_OAUTH_SCOPES_URL}"
    )
    if state:
        url = f"{url}&state={_quote_all(state)}"
    return url


class RequestDiscordClient:
    """Reads for a web request: one attempt, a short timeout, no backoff.

    ``DiscordClient`` backs off on rate limits (and its session retries),
    so one call can hold a web worker for minutes
    (``docs/architecture/external-limits.md``). A rate limit or timeout
    here is a ``requests.RequestException`` the caller turns into a 502,
    like ``agent_access/discord_api.py``. Only the reads a request needs.
    """

    TIMEOUT_SECONDS = 5

    def __init__(self, guild_id: int | str):
        self._client = DiscordClient.for_guild(guild_id)

    @classmethod
    def for_guild(cls, guild_id: int | str) -> "RequestDiscordClient":
        return cls(guild_id)

    def _get(self, url: str):
        _assert_discord_http_allowed()
        response = requests.get(
            url,
            headers={"Authorization": f"Bot {self._client.access_token}"},
            timeout=self.TIMEOUT_SECONDS,
        )
        if response.status_code == 429:
            retry = response.headers.get("Retry-After", "1")
            raise requests.RequestException(
                f"Discord rate limited; retry after {retry}s"
            )
        response.raise_for_status()
        return response.json()

    def get_current_user(self):
        return self._get(f"{BASE_URL}/users/@me")

    def get_user(self, user_id):
        return self._get(
            f"{BASE_URL}/guilds/{self._client.guild_id}/members/{user_id}"
        )

    def get_roles(self):
        return self._get(f"{BASE_URL}/guilds/{self._client.guild_id}/roles")

    def get_guild_channels_raw(self, guild_id):
        return self._get(f"{BASE_URL}/guilds/{guild_id}/channels")

    def get_bot_guilds_raw(self):
        """The servers the bot is in, each with the permissions it has
        there. The first 200: this feeds a page, not the guild sync."""
        return self._get(f"{BASE_URL}/users/@me/guilds?limit=200")

    def get_guild_member_raw(self, guild_id, user_id):
        return self._get(f"{BASE_URL}/guilds/{guild_id}/members/{user_id}")

    def get_guild_channels(self):
        """The server's text channels as ``{id, name, type}``."""
        rows = self._get(f"{BASE_URL}/guilds/{self._client.guild_id}/channels")
        return [
            {"id": int(row["id"]), "name": row["name"], "type": "text"}
            for row in rows
            if row.get("type") == 0
        ]


class DiscordClient(DiscordBaseClient):
    """Discord API Client"""

    @classmethod
    def for_guild(cls, guild_id: int | str) -> "DiscordClient":
        """Client bound to a specific Discord guild."""
        return cls(guild_id=guild_id)

    def exchange_code(self, code: str, redirect_uri: str):
        """Exchange OAuth code for ``(user_profile, access_token)``."""
        _assert_discord_http_allowed()
        data = {
            "client_id": settings.DISCORD_CLIENT_ID,
            "client_secret": settings.DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "scope": DISCORD_OAUTH_SCOPES,
        }
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        response = requests.post(
            "https://discord.com/api/oauth2/token",
            data=data,
            headers=headers,
            timeout=10,
        )

        if response.status_code >= 400:
            raise DiscordError.for_response(
                "Error exchanging token", "EXCHG_CODE", response
            )
        credentials = response.json()
        access_token = credentials["access_token"]
        response = requests.get(
            "https://discord.com/api/v6/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        if response.status_code >= 400:
            raise DiscordError.for_response(
                "Error fetching Discord profile", "GET_PROFILE", response
            )

        user = response.json()
        return user, access_token

    def add_guild_member(self, user_id: int | str, access_token: str) -> bool:
        """Add user to the guild via OAuth ``guilds.join`` (201/204 = success).
        True when this added them (201), False when they were already on it."""
        try:
            response = self.put(
                f"{BASE_URL}/guilds/{self.guild_id}/members/{user_id}",
                json={"access_token": access_token},
            )
        except requests.exceptions.HTTPError as exc:
            response = exc.response
            if response is None:
                raise
            logger.error(
                "Add Guild Member failed for user %s guild %s: %s %s",
                user_id,
                self.guild_id,
                response.status_code,
                response.text,
            )
            raise DiscordError.for_response(
                "Error adding Discord guild member",
                "GUILD_JOIN",
                response,
            ) from exc
        return response.status_code == 201

    def complete_oauth_login(self, code: str, redirect_uri: str) -> dict:
        """Exchange OAuth code and add the user to the guild; fail closed on join."""
        user, access_token = self.exchange_code(code, redirect_uri)
        self.add_guild_member(user["id"], access_token)
        return user

    def kick_guild_member(self, user_id: int | str, reason: str = ""):
        """Remove a member from this client's guild. `reason` shows in the
        server's audit log."""
        headers = {"X-Audit-Log-Reason": quote(reason[:512])} if reason else {}
        return self.delete(
            f"{BASE_URL}/guilds/{self.guild_id}/members/{user_id}",
            headers=headers,
        )

    def get_guild(self) -> dict:
        """This client's guild (owner_id, name, ...)."""
        return self.get(f"{BASE_URL}/guilds/{self.guild_id}")

    def get_invite(self, code: str) -> dict:
        """An invite and its server. 404 when it expired or was deleted."""
        return self.get(
            f"{BASE_URL}/invites/{_quote_all(code)}?with_expiration=true"
        )

    def get_channel(self, channel_id):
        """Get a discord channel by id (includes forum available_tags)."""
        return self.get(f"{BASE_URL}/channels/{channel_id}")

    def create_forum_thread(
        self,
        channel_id,
        title,
        message,
        applied_tags=None,
        components=None,
        allowed_mentions=None,
    ):
        """Create a forum thread in a discord channel.

        applied_tags: optional list of forum tag snowflake ids. Required by
        Discord when the forum channel has the REQUIRE_TAG flag enabled.
        components: optional Discord message component rows (buttons).
        allowed_mentions: who the starter message may ping; defaults to
        TEXT_ALLOWED_MENTIONS (no @everyone or @here).
        """
        payload = {
            "name": title,
            "message": {
                "content": message,
                "allowed_mentions": (
                    TEXT_ALLOWED_MENTIONS
                    if allowed_mentions is None
                    else allowed_mentions
                ),
            },
        }
        if components:
            payload["message"]["components"] = components
        if applied_tags:
            payload["applied_tags"] = [str(tag_id) for tag_id in applied_tags]
        return self.post(
            f"{BASE_URL}/channels/{channel_id}/threads",
            json=payload,
        )

    def create_forum_post(
        self, channel_id, title: str, payload: dict, files=(), applied_tags=()
    ):
        """Start a forum thread with a full message payload and attachments.

        files: (filename, bytes, content type) for each attachment.
        """
        body = {
            "name": title[:100],
            "message": _with_attachments(payload, files),
        }
        if applied_tags:
            body["applied_tags"] = [str(tag) for tag in applied_tags]
        return self.post(
            f"{BASE_URL}/channels/{channel_id}/threads",
            **_multipart(body, files),
        )

    def create_message_with_files(self, channel_id, payload: dict, files=()):
        """Post a message with attachments; see create_forum_post."""
        return self.post(
            f"{BASE_URL}/channels/{channel_id}/messages",
            **_multipart(_with_attachments(payload, files), files),
        )

    def replace_message(self, channel_id, message_id, payload: dict, files=()):
        """Edit a message, its attachments replaced by ``files``."""
        return self.patch(
            f"{BASE_URL}/channels/{channel_id}/messages/{message_id}",
            **_multipart(_with_attachments(payload, files), files),
        )

    def reopen_thread(self, thread_id, name: str = ""):
        """Unarchive a thread, which its messages can't be edited without,
        and rename it when ``name`` is given."""
        body: dict = {"archived": False}
        if name:
            body["name"] = name[:100]
        return self.patch(f"{BASE_URL}/channels/{thread_id}", json=body)

    def get_messages(self, channel_id, limit=100):
        """Get messages from a discord channel"""
        return self.get(
            f"{BASE_URL}/channels/{channel_id}/messages?limit={limit}",
        )

    def create_message(self, channel_id, message=None, payload=None):
        """Create a message in a discord channel
        Must have payload or message specified
        """
        if not message and not payload:
            raise ValueError("Must have message or payload specified")
        if not payload:
            payload = {
                "content": message,
                "allowed_mentions": TEXT_ALLOWED_MENTIONS,
            }
        return self.post(
            f"{BASE_URL}/channels/{channel_id}/messages",
            json=with_default_mentions(payload),
        )

    def create_dm_channel(self, discord_user_id: str) -> dict:
        """Open (or retrieve) a DM channel with a Discord user."""
        return self.post(
            f"{BASE_URL}/users/@me/channels",
            json={"recipient_id": discord_user_id},
        ).json()

    def send_dm(
        self, discord_user_id: str, message: str = None, payload: dict = None
    ) -> dict:
        """Send a direct message to a Discord user by their Discord snowflake ID."""
        channel = self.create_dm_channel(discord_user_id)
        return self.create_message(
            channel["id"], message=message, payload=payload
        )

    def update_message(
        self, channel_id, message_id, message=None, payload=None
    ):
        """Update a message in a discord channel
        Must have payload or message specified
        """
        if not message and not payload:
            raise ValueError("Must have message or payload specified")
        if not payload:
            payload = {
                "content": message,
                "allowed_mentions": TEXT_ALLOWED_MENTIONS,
            }
        return self.patch(
            f"{BASE_URL}/channels/{channel_id}/messages/{message_id}",
            json=with_default_mentions(payload),
        )

    def delete_message(self, channel_id, message_id):
        """Delete a message from a discord channel"""
        return self.delete(
            f"{BASE_URL}/channels/{channel_id}/messages/{message_id}",
        )

    def rename_thread(self, channel_id, name: str):
        """Rename a discord thread (max 100 characters)."""
        return self.patch(
            f"{BASE_URL}/channels/{channel_id}",
            json={
                "name": (name or "")[:100],
            },
        )

    def close_thread(self, channel_id):
        """Close a discord thread"""
        return self.patch(
            f"{BASE_URL}/channels/{channel_id}",
            json={
                "archived": True,
                "locked": True,
            },
        )

    def create_private_thread(self, channel_id, name: str) -> dict:
        """Create a private thread in a text channel that only the bot can
        add people to (invitable false)."""
        return self.post(
            f"{BASE_URL}/channels/{channel_id}/threads",
            json={
                "name": (name or "")[:100],
                "type": PRIVATE_THREAD,
                "invitable": False,
                "auto_archive_duration": 10080,
            },
        ).json()

    def add_thread_member(self, thread_id, discord_user_id):
        """Add a user to a thread."""
        return self.put(
            f"{BASE_URL}/channels/{thread_id}/thread-members/{discord_user_id}",
        )

    def remove_thread_member(self, thread_id, discord_user_id):
        """Remove a user from a thread (a missing member is not an error)."""
        return self.delete(
            f"{BASE_URL}/channels/{thread_id}/thread-members/{discord_user_id}",
        )

    def pin_message(self, channel_id, message_id):
        """Pin a message in a channel or thread."""
        return self.put(
            f"{BASE_URL}/channels/{channel_id}/pins/{message_id}",
        )

    def get_active_threads(self):
        """List active (unarchived) threads across the guild"""
        return self.get(
            f"{BASE_URL}/guilds/{self.guild_id}/threads/active",
        )

    def get_roles(self):
        """Get all roles from a discord server"""
        return self.get(
            f"{BASE_URL}/guilds/{self.guild_id}/roles",
        )

    def get_members(self):
        """Get all members from a discord server.

        Reads pages of 1000 until one comes back short. The guild's
        approximate member count can lag, and paging by it cut the list
        short without an error (#3639).
        """
        members = []
        highest_member_id = 0
        while True:
            response = self.get(
                f"{BASE_URL}/guilds/{self.guild_id}/members"
                f"?limit={MEMBER_PAGE}&after={highest_member_id}",
            )
            if not isinstance(response, list):
                # Never a short list: a cut-off read must not look whole.
                raise DiscordError(f"Unexpected member page: {response!r:.80}")
            if not response:
                break
            response = sorted(response, key=lambda x: int(x["user"]["id"]))
            highest_member_id = int(response[-1]["user"]["id"])
            members.extend(response)
            if len(response) < MEMBER_PAGE:
                break

        return members

    def create_role(self, name):
        """Create a role on a discord server"""
        return self.post(
            f"{BASE_URL}/guilds/{self.guild_id}/roles",
            json={
                "name": name,
            },
        )

    def edit_role(self, role_id, name):
        """Edit a role on a discord server"""
        return self.patch(
            f"{BASE_URL}/guilds/{self.guild_id}/roles/{role_id}",
            json={
                "name": name,
            },
        )

    def delete_role(self, role_id):
        """Delete a role from a discord server"""
        return self.delete(
            f"{BASE_URL}/guilds/{self.guild_id}/roles/{role_id}",
        )

    def get_current_user(self):
        """The bot user this token belongs to."""
        return self.get(f"{BASE_URL}/users/@me")

    def get_user(self, user_id):
        """Get a user from a discord server"""
        return self.get(
            f"{BASE_URL}/guilds/{self.guild_id}/members/{user_id}",
        )

    def update_user(self, user_id, nickname: str):
        """Update a user on a discord server. Nickname is truncated to Discord's 32-char limit."""
        nick = (nickname or "")[:DISCORD_NICKNAME_MAX_LENGTH]
        data = {
            "nick": nick,
        }
        return self.patch(
            f"{BASE_URL}/guilds/{self.guild_id}/members/{user_id}",
            json=data,
        )

    def add_user_role(self, user_id, role_id):
        """Add a role to a user"""
        return self.put(
            f"{BASE_URL}/guilds/{self.guild_id}/members/{user_id}/roles/{role_id}",
        )

    def remove_user_role(self, user_id, role_id):
        """Remove a role from a user"""
        return self.delete(
            f"{BASE_URL}/guilds/{self.guild_id}/members/{user_id}/roles/{role_id}",
        )

    def set_member_roles(self, user_id, role_ids, reason: str = ""):
        """Replace a member's roles in one call: all or nothing.

        Discord only checks the roles that change, so the list may hold
        managed roles and roles above the bot as long as they are kept.
        """
        headers = {"X-Audit-Log-Reason": quote(reason[:512])} if reason else {}
        return self.patch(
            f"{BASE_URL}/guilds/{self.guild_id}/members/{user_id}",
            json={"roles": [str(role_id) for role_id in role_ids]},
            headers=headers,
        )

    def get_guild_channels(self, guild_id=None):
        """Get all channels from a guild."""
        type_map = {
            0: "text",
            2: "voice",
            4: "category",
            5: "announcement",
            13: "stage",
            15: "forum",
        }
        target_guild_id = guild_id or self.guild_id
        channels = self.get(f"{BASE_URL}/guilds/{target_guild_id}/channels")
        return [
            {
                "id": int(channel["id"]),
                "name": channel["name"],
                "type": type_map.get(channel["type"], "unknown"),
                "guild_id": int(target_guild_id),
            }
            for channel in channels
        ]

    def create_scheduled_event(self, payload: dict) -> dict:
        """Create a guild scheduled event; returns the event object.

        The bot needs the Manage Events permission.
        """
        return self.post(
            f"{BASE_URL}/guilds/{self.guild_id}/scheduled-events",
            json=payload,
        ).json()

    def edit_scheduled_event(self, event_id, payload: dict) -> dict:
        """Modify a guild scheduled event (status 4 cancels it)."""
        return self.patch(
            f"{BASE_URL}/guilds/{self.guild_id}/scheduled-events/{event_id}",
            json=payload,
        ).json()

    def list_scheduled_events(self, with_user_count: bool = True) -> list:
        """The guild's scheduled events, with interested counts."""
        query = "?with_user_count=true" if with_user_count else ""
        return self.get(
            f"{BASE_URL}/guilds/{self.guild_id}/scheduled-events{query}"
        )

    def get_bot_guilds(self):
        """Get all guilds the bot user is a member of.

        Discord returns at most 200 per page. Reading only the first page
        would mark every other guild inactive on the next sync.
        """
        guilds = []
        after = None
        while True:
            query = f"?limit={BOT_GUILDS_PAGE}"
            if after:
                query += f"&after={after}"
            page = self.get(f"{BASE_URL}/users/@me/guilds{query}")
            guilds.extend(page)
            if len(page) < BOT_GUILDS_PAGE:
                break
            after = page[-1]["id"]
        return [
            {
                "id": int(guild["id"]),
                "name": guild["name"],
            }
            for guild in guilds
        ]

    def exchange_bot_code(self, code: str, redirect_uri: str) -> dict:
        """The server a bot install went to, from its OAuth code.

        Discord adds the bot when the person approves, and the code exchange
        returns the server it went to. Only this answer says which server
        it was: the guild_id on the callback URL can be edited.
        """
        _assert_discord_http_allowed()
        response = requests.post(
            "https://discord.com/api/oauth2/token",
            data={
                "client_id": settings.DISCORD_CLIENT_ID,
                "client_secret": settings.DISCORD_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10,
        )
        if response.status_code >= 400:
            raise DiscordError.for_response(
                "Error exchanging bot install code", "BOT_EXCHANGE", response
            )
        guild = response.json().get("guild")
        if not isinstance(guild, dict) or not guild.get("id"):
            raise DiscordError.for_response(
                "Bot install code has no guild", "BOT_NO_GUILD", response
            )
        return guild

    def create_channel_invite(self, channel_id, max_age: int) -> dict:
        """A new invite to the channel's server, never reused.

        Needs Create Instant Invite (and View Channel) in that channel.
        """
        return self.post(
            f"{BASE_URL}/channels/{channel_id}/invites",
            json={"max_age": max_age, "max_uses": 0, "unique": True},
        ).json()

    def set_channel_role_overwrite(self, channel_id, role_id, allow, deny):
        """Create or replace one role's permission overwrite on a channel."""
        return self.put(
            f"{BASE_URL}/channels/{channel_id}/permissions/{role_id}",
            json={"type": 0, "allow": str(allow), "deny": str(deny)},
        )

    def get_guild_channels_raw(self, guild_id) -> list:
        """A guild's channels as Discord sends them (with positions,
        parents and permission overwrites)."""
        return self.get(f"{BASE_URL}/guilds/{guild_id}/channels")

    def get_guild_member_raw(self, guild_id, user_id) -> dict:
        """One member of a guild as Discord sends it (with role ids)."""
        return self.get(f"{BASE_URL}/guilds/{guild_id}/members/{user_id}")

    def delete_invite(self, code: str):
        """Revoke an invite; a missing one is already gone."""
        return self.delete(f"{BASE_URL}/invites/{_quote_all(code)}")

    def leave_guild(self, guild_id):
        """The bot leaves a server."""
        return self.delete(f"{BASE_URL}/users/@me/guilds/{guild_id}")


# Discord's page size for GET /users/@me/guilds.
BOT_GUILDS_PAGE = 200


def discord_error_code(error: requests.HTTPError) -> int | None:
    """Discord's JSON error code (10003 Unknown Channel, 50013 Missing
    Permissions, ...) from a failed call, or None."""
    response = error.response
    if response is None:
        return None
    try:
        code = response.json().get("code")
    except ValueError:
        return None
    return code if isinstance(code, int) else None
