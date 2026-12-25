"""Keys, limits and the audit log for AI agents (Claude) reaching Discord,
ESI and Reddit.

The agent never holds the bot token. It calls the backend's MCP endpoint
(`agent_access/views.py`) with an `AgentKey`, and the backend makes the
Discord call itself, only through the tools in `agent_access/tools.py`.
ESI works the same way (`agent_access/esi_tools.py`): the agent never holds
a character's token, and reaches only the characters granted to its key.
Reddit too (`agent_access/reddit_tools.py`): the backend reads with the
alliance Reddit credentials, only in the allowed subreddits.
"""

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class AgentKey(models.Model):
    """A credential for one agent install (a cloud environment, one PC).

    Only a SHA-256 of the key is stored; the key is shown once, when it is
    created (`manage.py agent_key create` or the admin add form).
    """

    name = models.CharField(
        max_length=100,
        help_text='Where the key is used, e.g. "Claude cloud: Production".',
    )
    key_prefix = models.CharField(
        max_length=16,
        help_text="The start of the key, to recognise it. Not secret.",
    )
    key_hash = models.CharField(max_length=64, unique=True, editable=False)
    can_write = models.BooleanField(
        default=True,
        help_text=(
            "May use the write tools (send a message, react). Writes still "
            "need an allowed post target."
        ),
    )
    can_use_esi = models.BooleanField(
        default=False,
        help_text=(
            "May use the ESI endpoint, for the characters granted to this "
            "key under Agent ESI characters."
        ),
    )
    can_send_dms = models.BooleanField(
        default=True,
        db_default=True,
        help_text=(
            "May send direct messages to members who linked Discord on the "
            "site (send_direct_message). On for every key; needs write "
            "access too."
        ),
    )
    can_review_media = models.BooleanField(
        default=False,
        db_default=False,
        help_text=(
            "May use the media endpoint: list and review member media, and "
            "draft posts for a superuser to approve. It can never approve "
            "or publish."
        ),
    )
    esi_all_characters = models.BooleanField(
        default=False,
        help_text=(
            "With ESI access: may use every character with a stored ESI "
            "token, not only the granted ones."
        ),
    )
    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Stops working after this time. Empty: never expires.",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    last_used_ip = models.GenericIPAddressField(null=True, blank=True)
    grant = models.OneToOneField(
        "AgentGrant",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="admin_key",
        editable=False,
        help_text=(
            "Set on the key a superuser's sign-in uses for the admin tools. "
            "Its secret is never shown: it works only through that sign-in."
        ),
    )

    def __str__(self):
        return f"{self.name} ({self.key_prefix}…)"

    @property
    def is_active(self) -> bool:
        if self.revoked_at is not None:
            return False
        return self.expires_at is None or self.expires_at > timezone.now()


class AgentDiscordSettings(models.Model):
    """Kill switches. A single row (pk=1); see `get()`."""

    enabled = models.BooleanField(
        default=True,
        help_text="Off: the agent endpoint answers 503 to every request.",
    )
    writes_enabled = models.BooleanField(
        default=True,
        help_text="Off: every write tool is refused; reads still work.",
    )
    writes_per_minute = models.PositiveIntegerField(
        default=6, help_text="Per key."
    )
    writes_per_day = models.PositiveIntegerField(
        default=100, help_text="Per key."
    )
    dms_per_day = models.PositiveIntegerField(
        default=20,
        db_default=20,
        help_text="Direct messages per key per day, within writes_per_day.",
    )

    class Meta:
        verbose_name = "Agent Discord settings"
        verbose_name_plural = "Agent Discord settings"

    def __str__(self):
        return "Agent Discord settings"

    @classmethod
    def get(cls) -> "AgentDiscordSettings":
        row, _ = cls.objects.get_or_create(pk=1)
        return row


class AgentDiscordPostTarget(models.Model):
    """Where the agent may post. No row for a channel: writes are refused."""

    guild_id = models.CharField(max_length=32)
    channel_id = models.CharField(
        max_length=32,
        blank=True,
        help_text="Empty: any channel in the server.",
    )
    include_threads = models.BooleanField(
        default=True,
        help_text="Also allow threads whose parent is this channel.",
    )
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        unique_together = [("guild_id", "channel_id")]

    def __str__(self):
        where = self.channel_id or "any channel"
        return f"{self.guild_id} / {where}"


class AgentDiscordReadBlock(models.Model):
    """A server or channel the agent may not read (or post in)."""

    guild_id = models.CharField(max_length=32)
    channel_id = models.CharField(
        max_length=32,
        blank=True,
        help_text=(
            "Empty: the whole server. A channel also blocks its threads."
        ),
    )
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        unique_together = [("guild_id", "channel_id")]

    def __str__(self):
        where = self.channel_id or "whole server"
        return f"{self.guild_id} / {where}"


class AgentDiscordCall(models.Model):
    """One tool call, allowed or refused."""

    key = models.ForeignKey(
        AgentKey, on_delete=models.CASCADE, related_name="calls"
    )
    tool = models.CharField(max_length=64)
    is_write = models.BooleanField(default=False)
    guild_id = models.CharField(max_length=32, blank=True)
    channel_id = models.CharField(max_length=32, blank=True)
    arguments = models.JSONField(default=dict)
    ok = models.BooleanField(default=False)
    error = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["key", "is_write", "ok", "created_at"],
                name="agent_call_write_rate",
            ),
        ]

    def __str__(self):
        return (
            f"{self.tool} by {self.key_id} at {self.created_at:%Y-%m-%d %H:%M}"
        )


class AgentEsiSettings(models.Model):
    """Kill switch and limits for the ESI endpoint. A single row (pk=1)."""

    enabled = models.BooleanField(
        default=True,
        help_text="Off: the agent ESI endpoint refuses every request.",
    )
    calls_per_minute = models.PositiveIntegerField(
        default=30, help_text="Per key."
    )
    calls_per_day = models.PositiveIntegerField(
        default=1000, help_text="Per key."
    )
    blocked_paths = models.TextField(
        default="/mail",
        blank=True,
        help_text=(
            "One per line. A route containing any of these is refused, "
            'e.g. "/mail" blocks every character mail route.'
        ),
    )

    class Meta:
        verbose_name = "Agent ESI settings"
        verbose_name_plural = "Agent ESI settings"

    def __str__(self):
        return "Agent ESI settings"

    @classmethod
    def get(cls) -> "AgentEsiSettings":
        row, _ = cls.objects.get_or_create(pk=1)
        return row

    def blocked_fragments(self) -> list[str]:
        return [
            line.strip()
            for line in (self.blocked_paths or "").splitlines()
            if line.strip()
        ]


class AgentEsiCharacter(models.Model):
    """A character whose ESI token a key may use."""

    key = models.ForeignKey(
        AgentKey, on_delete=models.CASCADE, related_name="esi_characters"
    )
    character_id = models.BigIntegerField()
    note = models.CharField(
        max_length=200,
        blank=True,
        help_text='Why, e.g. "Debugging asset sync for help ticket #123".',
    )
    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="The grant stops working after this time. Empty: never.",
    )

    class Meta:
        verbose_name = "Agent ESI character"
        unique_together = [("key", "character_id")]

    def __str__(self):
        return f"{self.character_id} for {self.key}"

    @property
    def is_active(self) -> bool:
        return self.expires_at is None or self.expires_at > timezone.now()


class AgentEsiCall(models.Model):
    """One ESI tool call, allowed or refused."""

    key = models.ForeignKey(
        AgentKey, on_delete=models.CASCADE, related_name="esi_calls"
    )
    tool = models.CharField(max_length=64)
    character_id = models.BigIntegerField(null=True, blank=True)
    method = models.CharField(max_length=8, blank=True)
    path = models.CharField(max_length=300, blank=True)
    arguments = models.JSONField(default=dict)
    esi_status = models.PositiveIntegerField(null=True, blank=True)
    ok = models.BooleanField(default=False)
    error = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["key", "created_at"], name="agent_esi_call_rate"
            ),
        ]

    def __str__(self):
        return (
            f"{self.tool} {self.path} by {self.key_id} "
            f"at {self.created_at:%Y-%m-%d %H:%M}"
        )


DEFAULT_REDDIT_SUBREDDITS = "evejobs\neve\nMinmatarFleet"


class AgentRedditSettings(models.Model):
    """Kill switch, subreddit allowlist and limits for the Reddit endpoint.
    A single row (pk=1)."""

    enabled = models.BooleanField(
        default=True,
        help_text="Off: the agent Reddit endpoint refuses every request.",
    )
    subreddits = models.TextField(
        default=DEFAULT_REDDIT_SUBREDDITS,
        blank=True,
        help_text=(
            "One per line, without r/. Agents read only these subreddits, "
            "and a user's posts only where they were posted in one."
        ),
    )
    calls_per_minute = models.PositiveIntegerField(
        default=20,
        help_text=(
            "Per key. Reddit allows the whole app about 100 a minute, "
            "shared with the site's own Reddit calls."
        ),
    )
    calls_per_day = models.PositiveIntegerField(
        default=1000, help_text="Per key."
    )

    class Meta:
        verbose_name = "Agent Reddit settings"
        verbose_name_plural = "Agent Reddit settings"

    def __str__(self):
        return "Agent Reddit settings"

    @classmethod
    def get(cls) -> "AgentRedditSettings":
        row, _ = cls.objects.get_or_create(pk=1)
        return row

    def allowed_subreddits(self) -> dict[str, str]:
        """Lower-case name to name as written, for the allowlist."""
        names = {}
        for line in (self.subreddits or "").splitlines():
            name = line.strip().strip("/")
            if name[:2].lower() == "r/":
                name = name[2:]
            if name:
                names[name.lower()] = name
        return names


class AgentRedditCall(models.Model):
    """One Reddit tool call, allowed or refused."""

    key = models.ForeignKey(
        AgentKey, on_delete=models.CASCADE, related_name="reddit_calls"
    )
    tool = models.CharField(max_length=64)
    subreddit = models.CharField(max_length=64, blank=True)
    path = models.CharField(max_length=300, blank=True)
    arguments = models.JSONField(default=dict)
    reddit_status = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Empty when the call was refused or answered from cache.",
    )
    ok = models.BooleanField(default=False)
    error = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["key", "created_at"], name="agent_reddit_call_rate"
            ),
        ]

    def __str__(self):
        return (
            f"{self.tool} {self.path} by {self.key_id} "
            f"at {self.created_at:%Y-%m-%d %H:%M}"
        )


class AgentMediaSettings(models.Model):
    """Kill switch and limits for the media tools (publishing). One row."""

    enabled = models.BooleanField(
        default=True,
        help_text="Off: the media endpoint and the media admin tools refuse.",
    )
    writes_enabled = models.BooleanField(
        default=True,
        help_text="Off: reads still work; add_review and draft_post refuse.",
    )
    calls_per_minute = models.PositiveIntegerField(
        default=30, help_text="Per key."
    )

    class Meta:
        verbose_name = "Agent media settings"
        verbose_name_plural = "Agent media settings"

    def __str__(self):
        return "Agent media settings"

    @classmethod
    def get(cls) -> "AgentMediaSettings":
        row, _ = cls.objects.get_or_create(pk=1)
        return row


class AgentMediaCall(models.Model):
    """One media tool call, allowed or refused."""

    key = models.ForeignKey(
        AgentKey, on_delete=models.CASCADE, related_name="media_calls"
    )
    tool = models.CharField(max_length=64)
    is_write = models.BooleanField(default=False)
    submission_id = models.PositiveIntegerField(null=True, blank=True)
    arguments = models.JSONField(default=dict)
    ok = models.BooleanField(default=False)
    error = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["key", "created_at"], name="agent_media_call_rate"
            ),
        ]

    def __str__(self):
        return (
            f"{self.tool} by {self.key_id} "
            f"at {self.created_at:%Y-%m-%d %H:%M}"
        )


# Pilot sign-in (OAuth 2.1 for MCP): docs/auth/agent-pilot-sign-in.md.

SCOPE_PILOT = "pilot"
SCOPE_ADMIN = "admin"


DEFAULT_REDIRECT_URIS = "\n".join(
    (
        "https://claude.ai/api/mcp/auth_callback",
        "https://claude.com/api/mcp/auth_callback",
        "https://chatgpt.com/connector_platform_oauth_redirect",
    )
)


class AgentPilotSettings(models.Model):
    """Kill switches and limits for pilot sign-in. A single row (pk=1)."""

    enabled = models.BooleanField(
        default=False,
        help_text=(
            "Off: nobody can sign in, and every pilot token is refused. "
            "Off until launch."
        ),
    )
    admin_enabled = models.BooleanField(
        default=False,
        help_text=(
            "Off: no admin-scope sign-ins, and turning it off revokes "
            "every admin grant."
        ),
    )
    calls_per_minute = models.PositiveIntegerField(
        default=30, help_text="Per pilot, on the pilot endpoint."
    )
    calls_per_day = models.PositiveIntegerField(
        default=1000, help_text="Per pilot, on the pilot endpoint."
    )
    refusals_to_revoke = models.PositiveIntegerField(
        default=5,
        help_text=(
            "Refused tool calls within 10 minutes that revoke the grant."
        ),
    )
    changes_per_day = models.PositiveIntegerField(
        default=50,
        help_text="Changes a pilot's assistants may make right away in 24 hours.",
    )
    price_step_percent = models.PositiveIntegerField(
        default=20,
        db_default=20,
        help_text="A price an assistant moves further than this needs two "
        "pieces of evidence, and the approver sees a warning.",
    )
    price_step_most = models.PositiveIntegerField(
        default=50,
        db_default=50,
        help_text="An assistant can't ask for a price step above this %.",
    )
    price_drift_percent = models.PositiveIntegerField(
        default=50,
        db_default=50,
        help_text="The most a price may move in 7 days with an assistant's "
        "change in it, every step added up, in %.",
    )
    changes_in_request = models.PositiveIntegerField(
        default=20,
        db_default=20,
        help_text="The most changes in one request for approval.",
    )
    requests_waiting = models.PositiveIntegerField(
        default=3,
        db_default=3,
        help_text="Requests one pilot may have waiting in one area.",
    )
    allowed_redirect_uris = models.TextField(
        default=DEFAULT_REDIRECT_URIS,
        blank=True,
        help_text=(
            "Callback URLs AI apps may sign in through, one per line, "
            "matched exactly (no wildcards). Each must be https. "
            "ChatGPT's connector callback with a per-connector id "
            "(https://chatgpt.com/connector/oauth/<id>) must be added here "
            "by hand, copied from the app's connector page. Anything not "
            "listed is refused."
        ),
    )
    allow_loopback_redirects = models.BooleanField(
        default=True,
        help_text=(
            "Allow http callbacks on the pilot's own machine (localhost, "
            "127.0.0.1, [::1]): Claude Code and Gemini CLI use them."
        ),
    )

    class Meta:
        verbose_name = "Agent pilot sign-in settings"
        verbose_name_plural = "Agent pilot sign-in settings"

    def __str__(self):
        return "Agent pilot sign-in settings"

    @classmethod
    def get(cls) -> "AgentPilotSettings":
        row, _ = cls.objects.get_or_create(pk=1)
        return row

    @property
    def redirect_uri_list(self) -> list[str]:
        return [
            line.strip()
            for line in (self.allowed_redirect_uris or "").splitlines()
            if line.strip()
        ]

    def clean(self):
        # pylint: disable-next=import-outside-toplevel
        from django.core.exceptions import ValidationError

        problems = []
        for uri in self.redirect_uri_list:
            problem = redirect_uri_problem(uri)
            if problem:
                problems.append(f"{uri[:80]}: {problem}")
        if problems:
            raise ValidationError({"allowed_redirect_uris": problems})


class AgentArea(models.TextChoices):
    """An area of the site whose pilot tools have their own switch."""

    FLEETS = "fleets", "Fleets"
    SHIPS = "ships", "Ships, doctrines and skills"
    SRP = "srp", "SRP"
    TRIBES = "tribes", "Tribes"
    CORPORATIONS = "corporations", "Corporations"
    FREIGHT = "freight", "Freight and buyback"
    INDUSTRY = "industry", "Industry"
    MARKET = "market", "Market and LP"
    STRUCTURES = "structures", "Structures and intel"
    CAMPAIGNS = "campaigns", "Campaigns"
    LEARNING = "learning", "Learning"
    TASKS = "tasks", "Tasks, help and your settings"
    CONTENT = "content", "Content and site settings"


class AgentAreaSwitch(models.Model):
    """Whether assistants get one area's tools (#3850). An area without a
    row is off."""

    area = models.CharField(
        max_length=32, choices=AgentArea.choices, unique=True
    )
    enabled = models.BooleanField(
        default=False,
        help_text="Off: no pilot is offered this area's tools.",
    )
    changes = models.BooleanField(
        default=False,
        help_text=(
            "Off: assistants only read this area. On, with the area on: "
            "they also get its tools that change something."
        ),
    )

    class Meta:
        verbose_name = "Agent area switch"
        verbose_name_plural = "Agent area switches"
        ordering = ["area"]

    def __str__(self):
        return f"{self.get_area_display()}: {'on' if self.enabled else 'off'}"

    @classmethod
    def switched_on(cls) -> frozenset[str]:
        return frozenset(
            cls.objects.filter(enabled=True).values_list("area", flat=True)
        )

    @classmethod
    def changes_on(cls) -> frozenset[str]:
        return frozenset(
            cls.objects.filter(enabled=True, changes=True).values_list(
                "area", flat=True
            )
        )


def redirect_uri_problem(uri: str) -> str:
    """Why this can't be an allowlisted callback, or "" when it can."""
    # pylint: disable-next=import-outside-toplevel
    from urllib.parse import urlsplit

    if len(uri) > 500:
        return "longer than 500 characters"
    try:
        parts = urlsplit(uri)
        parts.port  # pylint: disable=pointless-statement
    except ValueError:
        return "not a valid URL"
    if parts.scheme != "https" or not parts.hostname:
        return "must be an https URL"
    if "@" in parts.netloc or parts.query or parts.fragment:
        return "no user, query or fragment allowed"
    if "*" in uri or any(c.isspace() for c in uri):
        return "no wildcards or spaces"
    return ""


class AgentOAuthClient(models.Model):
    """A client that registered itself (RFC 7591), e.g. Claude."""

    client_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=100, blank=True)
    redirect_uris = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    created_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "Agent OAuth client"

    def __str__(self):
        return f"{self.name or 'client'} ({str(self.client_id)[:12]}…)"


class AgentGrant(models.Model):
    """One pilot's sign-in from one client: what they allowed, until when."""

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="agent_grants"
    )
    client = models.ForeignKey(
        AgentOAuthClient, on_delete=models.CASCADE, related_name="grants"
    )
    scope = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    created_ip = models.GenericIPAddressField(null=True, blank=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=200, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    last_used_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "Agent sign-in"
        indexes = [
            models.Index(
                fields=["user", "revoked_at"], name="agent_grant_user"
            ),
        ]

    def __str__(self):
        return f"{self.user} via {self.client} ({self.scope})"

    @property
    def scopes(self) -> set[str]:
        return set(self.scope.split())

    @property
    def is_admin(self) -> bool:
        return SCOPE_ADMIN in self.scopes

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and self.expires_at > timezone.now()


class AgentAuthCode(models.Model):
    """A single-use authorization code. Only its hash is stored."""

    code_hash = models.CharField(max_length=64, unique=True)
    client = models.ForeignKey(AgentOAuthClient, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    redirect_uri = models.CharField(max_length=500)
    code_challenge = models.CharField(max_length=128)
    scope = models.CharField(max_length=100)
    resource = models.CharField(max_length=300)
    created_ip = models.GenericIPAddressField(null=True, blank=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    grant = models.ForeignKey(
        AgentGrant,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
        help_text="The grant this code became; a reused code revokes it.",
    )


class AgentToken(models.Model):
    """An access or refresh token of a grant. Only its hash is stored."""

    ACCESS = "access"
    REFRESH = "refresh"

    grant = models.ForeignKey(
        AgentGrant, on_delete=models.CASCADE, related_name="tokens"
    )
    kind = models.CharField(
        max_length=8, choices=[(ACCESS, "Access"), (REFRESH, "Refresh")]
    )
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="A refresh token is spent when it is used; reuse revokes.",
    )


class AgentPilotCall(models.Model):
    """One call on the pilot endpoint, allowed or refused."""

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="agent_pilot_calls"
    )
    grant = models.ForeignKey(
        AgentGrant, null=True, on_delete=models.SET_NULL, related_name="calls"
    )
    tool = models.CharField(max_length=64)
    arguments = models.JSONField(default=dict)
    ok = models.BooleanField(default=False)
    refused = models.BooleanField(
        default=False,
        help_text="Asked for a tool or resource the pilot may not use.",
    )
    error = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["user", "created_at"], name="agent_pilot_call_rate"
            ),
            models.Index(
                fields=["grant", "refused", "created_at"],
                name="agent_pilot_call_refused",
            ),
        ]

    def __str__(self):
        return f"{self.tool} by {self.user_id} at {self.created_at:%Y-%m-%d %H:%M}"


class AgentChange(models.Model):
    """One change an assistant previewed, and what became of it (#3850).

    The preview writes the old and new value, so both are kept whatever the
    save does. Previews that were never used go in the daily clean-up."""

    class Status(models.TextChoices):
        PREVIEW = "preview", "Previewed"
        SAVING = "saving", "Saving"
        SAVED = "saved", "Saved"
        # Confirmed, and waiting on the pilot's draft (drafts.py).
        DRAFT = "draft", "On the draft"
        DROPPED = "dropped", "Taken off the draft"
        SENT = "sent", "Sent for approval"
        REFUSED = "refused", "Refused by the site"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="agent_changes"
    )
    grant = models.ForeignKey(
        AgentGrant, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    area = models.CharField(max_length=32, choices=AgentArea.choices)
    tool = models.CharField(max_length=64)
    action = models.CharField(max_length=64)
    target = models.CharField(max_length=200)
    arguments = models.JSONField(default=dict)
    before = models.TextField()
    after = models.TextField()
    # What Undo needs beyond the text of `before`.
    old = models.JSONField(default=dict, blank=True)
    # For a change on a settings screen: what is asked for, as
    # manage_hub.assistant_requests.Ask has it, what speaks for it
    # (evidence, effect, warning), and the request it went in.
    # Null: a row the release before wrote during a deploy.
    ask = models.JSONField(default=dict, blank=True, null=True)
    case = models.JSONField(default=dict, blank=True, null=True)
    request = models.ForeignKey(
        "manage_hub.AssistantRequest",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reason = models.CharField(max_length=500, blank=True, default="")
    answers = models.JSONField(default=list)
    code_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PREVIEW
    )
    error = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    saved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Agent change"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "saved_at"])]

    def __str__(self):
        return f"{self.tool} {self.action}: {self.target} ({self.status})"
