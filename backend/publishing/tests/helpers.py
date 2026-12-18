"""Shared fixtures for the publishing tests: fake B2, fake HTTP, users."""

from __future__ import annotations

import io
import json
from contextlib import ExitStack, contextmanager
from unittest import mock

from cryptography.fernet import Fernet
from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.test import override_settings
from PIL import Image

from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from publishing import credentials, storage
from publishing.models import Platform

TEST_KEY = Fernet.generate_key().decode()

PUBLISHING_SETTINGS = {
    "PUBLISHING_B2_ENDPOINT": "https://b2.test",
    "PUBLISHING_B2_KEY_ID": "id",
    "PUBLISHING_B2_APPLICATION_KEY": "secret",
    "PUBLISHING_B2_BUCKET": "bucket",
    "PUBLISHING_ENCRYPTION_KEYS": TEST_KEY,
    "INSTAGRAM_APP_ID": "ig-app",
    "INSTAGRAM_APP_SECRET": "ig-secret",
    "INSTAGRAM_CONFIG_ID": "ig-config",
    "YOUTUBE_CLIENT_ID": "yt-client",
    "YOUTUBE_CLIENT_SECRET": "yt-secret",
    "TIKTOK_CLIENT_KEY": "tt-key",
    "TIKTOK_CLIENT_SECRET": "tt-secret",
}


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body if body is not None else {}
        self.headers = headers or {}

    def json(self):
        if isinstance(self._body, (dict, list)):
            return self._body
        return json.loads(self._body)


class FakeHttp:
    """Answers requests by (method, url fragment), and records them."""

    def __init__(self, routes):
        # routes: list of (method, fragment, response or callable)
        self.routes = list(routes)
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        for route_method, fragment, answer in self.routes:
            if route_method == method and fragment in url:
                return (
                    answer(method, url, kwargs) if callable(answer) else answer
                )
        raise AssertionError(f"Unexpected request {method} {url}")

    def count(self, method, fragment):
        return sum(
            1 for m, u, _ in self.calls if m == method and fragment in u
        )


@contextmanager
def _discord_signals_off():
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import group_post_save, user_group_changed

    hooks = (
        (
            signals.m2m_changed,
            user_group_changed,
            User.groups.through,
            "user_group_changed",
        ),
        (signals.post_save, group_post_save, Group, "group_post_save"),
    )
    for signal, receiver, sender, uid in hooks:
        signal.disconnect(receiver, sender=sender, dispatch_uid=uid)
    try:
        yield
    finally:
        for signal, receiver, sender, uid in hooks:
            signal.connect(receiver, sender=sender, dispatch_uid=uid)


class PublishingTestMixin:
    """Settings that make publishing open, a fake bucket, two users."""

    def setUp(self):
        super().setUp()
        self._stack = ExitStack()
        self._stack.enter_context(override_settings(**PUBLISHING_SETTINGS))
        self.bucket = self._stack.enter_context(
            storage.use_storage(storage.FakeStorage())
        )
        self.addCleanup(self._stack.close)
        # Creating a group would create its Discord role; no network in tests.
        self._stack.enter_context(_discord_signals_off())
        group, _ = Group.objects.get_or_create(name="Media Submitters")
        SyncCommand().handle()
        clear_feature_cache()
        self.submitter = User.objects.create_user("submitter")
        self.submitter.groups.add(group)
        self.outsider = User.objects.create_user("outsider")
        self.superuser = User.objects.create_superuser("boss")
        clear_feature_cache()

    def link(self, platform=Platform.YOUTUBE, **extra):
        return credentials.save(
            platform,
            account_id=extra.get("account_id", "UC123"),
            account_name="Minmatar Fleet",
            access="access-token",
            refresh="refresh-token",
            expires_at=extra.get("expires_at"),
            scopes=[],
            user=self.superuser,
        )

    def patch_http(self, module, routes):
        fake = FakeHttp(routes)
        self._stack.enter_context(mock.patch.object(module, "http", fake))
        return fake


def png_bytes(width, height, color=(200, 40, 40)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), color).save(out, "PNG")
    return out.getvalue()


def probe_json(
    *,
    width=1920,
    height=1080,
    fps="60/1",
    seconds=120.0,
    video_bitrate=12_000_000,
    audio=True,
    codec="h264",
):
    streams = [
        {
            "codec_type": "video",
            "codec_name": codec,
            "width": width,
            "height": height,
            "avg_frame_rate": fps,
            "bit_rate": str(video_bitrate),
        }
    ]
    if audio:
        streams.append(
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "channels": 2,
                "sample_rate": "48000",
                "bit_rate": "192000",
            }
        )
    return {
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "duration": str(seconds),
        },
        "streams": streams,
    }
