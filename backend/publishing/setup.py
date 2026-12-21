"""The publishing setup page: each step, whether it is done, its test.

Secrets are never shown or typed here: the page says whether each one is
set in production's environment and whether it works. YouTube, Instagram
and TikTok are linked by signing in on Google's, Meta's and TikTok's own
pages. TikTok is optional: the page is ready without it.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.utils import timezone

from app.cache import cache_get
from groups.models import PilotFeature
from publishing import crypto, instagram, storage, tiktok, youtube
from publishing.models import (
    InstagramPost,
    Platform,
    PublishingCredential,
    PublishingSettings,
    YouTubePost,
)
from publishing.tasks import HEARTBEAT_KEY

ENCRYPTION_KEY_COMMAND = (
    'python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())"'
)
HEARTBEAT_FRESH = timedelta(minutes=12)


def _step(key, title, done, detail, checks=(), action_url="", testable=False):
    return {
        "key": key,
        "title": title,
        "done": bool(done),
        "detail": detail,
        "checks": list(checks),
        "action_url": action_url,
        "testable": testable,
    }


def _credential_step(platform: str, title: str, prerequisites: list[str]):
    credential = PublishingCredential.objects.filter(platform=platform).first()
    if credential is None:
        return _step(
            platform,
            title,
            False,
            "Not linked. Press Connect and sign in as the account's owner.",
            prerequisites,
            testable=False,
        )
    detail = f"Linked to {credential.account_name or credential.account_id}"
    if credential.linked_by:
        detail += f" by {credential.linked_by.username}"
    detail += f" on {credential.linked_at:%d %b %Y}."
    if credential.token_expires_at and platform == Platform.INSTAGRAM:
        detail += (
            f" The sign-in runs until {credential.token_expires_at:%d %b %Y}."
        )
    if credential.refresh_expires_at and platform == Platform.TIKTOK:
        detail += (
            " The sign-in runs until "
            f"{credential.refresh_expires_at:%d %b %Y}; link it again before."
        )
    if credential.last_error:
        detail += f" Last error: {credential.last_error}"
    detail += _stats_note(credential)
    done = not credential.last_error
    return _step(platform, title, done, detail, prerequisites, testable=True)


def _stats_note(credential: PublishingCredential) -> str:
    """How reading the posts' numbers goes. It never makes the step undone:
    posting works without it."""
    posts = {
        Platform.YOUTUBE: YouTubePost,
        Platform.INSTAGRAM: InstagramPost,
    }.get(credential.platform)
    if posts is None:
        return ""
    note = ""
    if credential.stats_read_at:
        note += f" Post stats last read {credential.stats_read_at:%d %b %H:%M}"
        note += " EVE time."
    if credential.stats_error:
        return f"{note} Post stats couldn't be read: {credential.stats_error}."
    failing = posts.objects.exclude(stats_error="").count()
    if failing:
        note += (
            f" Stats of {failing} post{'' if failing == 1 else 's'} couldn't "
            "be read; the reason is on the post in the admin."
        )
    if credential.insights_granted is False:
        note += (
            " Views, reach and saves aren't granted: add "
            "instagram_manage_insights to the configuration, then connect "
            "again."
        )
    return note


def _submitters_step():
    feature = PilotFeature.objects.filter(code="publishing.submit").first()
    groups = list(feature.auth_groups.all()) if feature else []
    if not groups:
        groups = list(Group.objects.filter(name="Media Submitters"))
    holders = sorted(
        {u.username for g in groups for u in g.user_set.filter(is_active=True)}
    )
    names = ", ".join(g.name for g in groups) or "no group"
    detail = (
        f"Submitters come from {names}: {len(holders)} "
        f"{'person' if len(holders) == 1 else 'people'}"
        + (f" ({', '.join(holders[:10])})." if holders else ".")
        + " Thinkspeak chiefs give the Media submitter rank on the group page."
    )
    return _step("submitters", "Submitters", bool(holders), detail)


def _agent_step():
    # pylint: disable=import-outside-toplevel
    from agent_access.models import AgentKey, AgentMediaSettings
    from publishing.models import AgentReview

    keys = AgentKey.objects.filter(can_review_media=True, revoked_at=None)
    last = AgentReview.objects.order_by("-created_at").first()
    on = AgentMediaSettings.get().enabled
    detail = (
        f"{keys.count()} service key(s) may review media; superusers' own "
        "Claude sign-ins (admin scope) can too. "
        + ("Agent media tools are on." if on else "Agent media tools are off.")
        + (
            f" Last review {last.created_at:%d %b %H:%M}."
            if last
            else " No reviews yet."
        )
    )
    return _step("agents", "Agent reviews", on, detail)


def _worker_step():
    beat = cache_get(HEARTBEAT_KEY) or {}
    at = beat.get("at")
    fresh = False
    if at:
        fresh = timezone.now() - datetime.fromisoformat(at) < HEARTBEAT_FRESH
    ffmpeg = beat.get("ffmpeg") or ""
    if not at:
        detail = (
            "The media worker hasn't answered. Add the celery-media service "
            "to production (docker-compose-prod.yml) and deploy."
        )
    elif not fresh:
        detail = f"The media worker last answered at {at}; it may be down."
    elif not ffmpeg:
        detail = "The media worker runs, but without ffmpeg."
    else:
        detail = f"The media worker answered recently ({ffmpeg})."
    return _step("worker", "Media worker", fresh and bool(ffmpeg), detail)


def steps() -> list[dict]:
    row = PublishingSettings.get()
    b2_ok = storage.configured()
    youtube_prereqs = [
        "Google Cloud (the creators app's project): YouTube Data API on, "
        "consent screen In production.",
        f"Add {youtube.redirect_url()} to the OAuth client's redirect URIs.",
    ]
    instagram_prereqs = [
        "Instagram: switch @minmatarfleet to a professional account.",
        "Meta: an app in a business portfolio with the Instagram API use "
        "case, API setup with Unified login, a configuration whose token is "
        "a System-user access token; add the account in step 2.",
        "The configuration's permissions: instagram_basic, "
        "instagram_content_publish and, for posts' views, reach and saves, "
        "instagram_manage_insights.",
        f"Add {instagram.redirect_url()} as the configuration's redirect URL.",
        "Production: set INSTAGRAM_APP_ID and INSTAGRAM_APP_SECRET (App "
        "settings, Basic) and INSTAGRAM_CONFIG_ID"
        + (" (set)." if instagram.configured() else " (not set yet)."),
    ]
    tiktok_prereqs = [
        "TikTok for Developers: an app with Login Kit and the Content Posting "
        "API, scopes user.info.basic, video.upload and video.publish (Direct "
        "Post on), approved by TikTok. Posts are private until TikTok's "
        "Direct Post audit passes.",
        f"Add {tiktok.redirect_url()} as the Login Kit redirect URI.",
        "Production: set TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET"
        + (
            " (set, but a sandbox key: clips never reach the account; use "
            "the production app's keys and connect again)."
            if tiktok.sandbox()
            else " (set)." if tiktok.configured() else " (not set yet)."
        ),
    ]
    official = _official_youtube_channel()
    discord_detail = (
        f"YouTube videos: {official or 'not announced'}. "
        f"Instagram posts: {row.instagram_discord_channel_id or 'not announced'}. "
        f"TikTok posts: {row.tiktok_discord_channel_id or 'not announced'}. "
        f"Stories' #news versions: {row.news_discord_channel_id or 'off'}."
    )
    return [
        _step(
            "storage",
            "Storage (Backblaze B2)",
            b2_ok,
            (
                "The bucket's key is set in production."
                if b2_ok
                else "Not set: make the bucket and key, then the maintainer sets "
                "PUBLISHING_B2_ENDPOINT, _REGION, _KEY_ID, _APPLICATION_KEY and "
                "_BUCKET."
            ),
            [
                "A private bucket, and an application key limited to it.",
                "The CORS rules and lifecycle rule below, pasted in.",
            ],
            testable=b2_ok,
        ),
        _step(
            "encryption",
            "Encryption key",
            crypto.is_configured(),
            (
                "PUBLISHING_ENCRYPTION_KEYS is set."
                if crypto.is_configured()
                else "Not set: the maintainer runs the command below and sets "
                "PUBLISHING_ENCRYPTION_KEYS for app, beat and celery-media."
            ),
            testable=crypto.is_configured(),
        ),
        _worker_step(),
        _credential_step(Platform.YOUTUBE, "YouTube", youtube_prereqs),
        _credential_step(Platform.INSTAGRAM, "Instagram", instagram_prereqs),
        _credential_step(Platform.TIKTOK, "TikTok", tiktok_prereqs),
        _step(
            "discord",
            "Discord announcements",
            bool(
                official
                or row.instagram_discord_channel_id
                or row.tiktok_discord_channel_id
                or row.news_discord_channel_id
            ),
            discord_detail,
        ),
        _submitters_step(),
        _agent_step(),
    ]


def _official_youtube_channel() -> str:
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import _official_youtube_account

    account = _official_youtube_account()
    return (account.discord_channel_id or "").strip() if account else ""


def page() -> dict:
    all_steps = steps()
    required = {"storage", "encryption", "worker", "youtube", "instagram"}
    ready = all(s["done"] for s in all_steps if s["key"] in required)
    row = PublishingSettings.get()
    return {
        "steps": all_steps,
        "ready": ready,
        "youtube_redirect_url": youtube.redirect_url(),
        "instagram_redirect_url": instagram.redirect_url(),
        "tiktok_redirect_url": tiktok.redirect_url(),
        "cors_rules": storage.cors_rules(),
        "lifecycle_rules": storage.LIFECYCLE_RULES,
        "encryption_key_command": ENCRYPTION_KEY_COMMAND,
        "youtube_discord_channel_id": _official_youtube_channel(),
        "instagram_discord_channel_id": row.instagram_discord_channel_id,
        "tiktok_discord_channel_id": row.tiktok_discord_channel_id,
        "news_discord_channel_id": row.news_discord_channel_id,
    }


def run_test(step: str) -> tuple[bool, str]:
    if step == "storage":
        problem = storage.self_test()
        return (
            not problem,
            problem or "Wrote, read and deleted a file; CORS allows the site.",
        )
    if step == "encryption":
        problem = crypto.self_test()
        return not problem, problem or "Encrypted and decrypted a value."
    if step == "youtube":
        problem = youtube.test_connection()
        return not problem, problem or "Read the linked channel."
    if step == "instagram":
        problem = instagram.test_connection()
        return not problem, problem or "Read the linked account."
    if step == "tiktok":
        problem = tiktok.test_connection()
        return not problem, problem or "Read the linked account."
    return False, "There is no test for that step."


def set_discord_channels(
    youtube_channel_id: str,
    instagram_channel_id: str,
    tiktok_channel_id: str = "",
    news_channel_id: str | None = None,
):
    """news_channel_id None leaves the #news channel as it is."""
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import _official_youtube_account

    for value in (
        youtube_channel_id,
        instagram_channel_id,
        tiktok_channel_id,
        news_channel_id,
    ):
        if value and not value.isdigit():
            raise ValueError("A Discord channel id is a number")
    row = PublishingSettings.get()
    row.instagram_discord_channel_id = instagram_channel_id
    row.tiktok_discord_channel_id = tiktok_channel_id
    if news_channel_id is not None:
        row.news_discord_channel_id = news_channel_id
    row.save(
        update_fields=[
            "instagram_discord_channel_id",
            "tiktok_discord_channel_id",
            "news_discord_channel_id",
        ]
    )
    account = _official_youtube_account()
    if account is None:
        if youtube_channel_id:
            raise ValueError(
                "Link the official YouTube account in the creators admin first"
            )
        return
    account.discord_channel_id = youtube_channel_id
    account.save(update_fields=["discord_channel_id", "updated_at"])


def is_production_like() -> bool:
    return not getattr(settings, "DEBUG", False)
