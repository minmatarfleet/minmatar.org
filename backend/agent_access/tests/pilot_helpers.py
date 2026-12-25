"""Shared set-up for the pilot sign-in tests: pilots, features and a
complete OAuth sign-in through the real endpoints."""

import base64
import hashlib
import json
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import Group, Permission, User
from django.core.cache import cache
from django.db.models import signals
import factory

from agent_access import oauth
from agent_access.models import AgentPilotSettings
from app.test import TestCase
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import (
    AffiliationType,
    PilotFeature,
    UserAffiliation,
    UserCommunityStatus,
)

REDIRECT = "https://claude.ai/api/mcp/auth_callback"
# Claude Code: a callback on the pilot's own machine.
LOOPBACK = "http://127.0.0.1:33418/callback"
VERIFIER = "v" * 43 + "erifier-for-tests"
IP = "203.0.113.7"
OTHER_IP = "198.51.100.9"
MCP = "/api/agent/mcp"
INDUSTRY_TOOL_NAMES = (
    "plan_industry_job",
    "quote_invention",
    "list_industry_facilities",
    "get_system_industry",
    "get_refine_rate",
)
FL33T = 99011978
BUILD = 99012009


def challenge(verifier: str = VERIFIER) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


class PilotTestCase(TestCase):
    # The connector's callback: claude.ai unless a test case says otherwise.
    redirect = REDIRECT

    def setUp(self):
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        cache.clear()
        clear_feature_cache()
        SyncCommand().handle()
        self.alliance = AffiliationType.objects.create(
            name="Alliance",
            group=Group.objects.create(name="Alliance Test"),
            priority=10,
            default=False,
        )
        PilotFeature.objects.get(code=oauth.USE_FEATURE).affiliations.set(
            [self.alliance]
        )
        clear_feature_cache()
        AgentPilotSettings.objects.update_or_create(
            pk=1, defaults={"enabled": True, "admin_enabled": True}
        )
        notify = mock.patch("notifications.service.notify_user")
        self.notify = notify.start()
        self.addCleanup(notify.stop)

    def tearDown(self):
        clear_feature_cache()

    # People -------------------------------------------------------------

    def member(self, username="pilot") -> User:
        user = User.objects.create_user(username=username)
        UserAffiliation.objects.create(user=user, affiliation=self.alliance)
        return user

    def superuser(self, username="admin") -> User:
        return User.objects.create_superuser(username=username)

    def guest(self, username="guest") -> User:
        return User.objects.create_user(username=username)

    def character(self, user, character_id, corporation_id=None):
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            return EveCharacter.objects.create(
                character_id=character_id,
                character_name=f"Pilot {character_id}",
                user=user,
                corporation_id=corporation_id,
            )

    def main_in(self, user, character_id, corporation_id):
        """Give the user a main character in this corporation."""
        character = self.character(user, character_id, corporation_id)
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            EvePlayer.objects.update_or_create(
                user=user,
                defaults={
                    "primary_character": character,
                    "nickname": user.username,
                },
            )
        return character

    def corporation(self, corporation_id, alliance_id=FL33T, ceo=None):
        """A member corporation; `ceo` is a user whose character leads it."""
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            alliance, _ = EveAlliance.objects.get_or_create(
                alliance_id=alliance_id, defaults={"name": f"A{alliance_id}"}
            )
            corporation = EveCorporation.objects.create(
                corporation_id=corporation_id,
                name=f"Corp {corporation_id}",
                ticker=f"C{corporation_id % 1000}",
                alliance=alliance,
            )
            if ceo is not None:
                corporation.ceo = self.character(
                    ceo, corporation_id + 1, corporation_id
                )
                corporation.save()
        return corporation

    def add_director(self, corporation, user, character_id):
        corporation.directors.add(
            self.character(user, character_id, corporation.corporation_id)
        )

    def make_executor(self, corporation):
        EveAlliance.objects.filter(pk=corporation.alliance_id).update(
            executor_corporation_id=corporation.corporation_id
        )

    def readiness_tribe(self, chief, members=()):
        """Pulse's Readiness group, led by `chief` (the default holder of
        the doctrine review feature), with `members` in it."""
        # pylint: disable-next=import-outside-toplevel
        from tribes.models import Tribe, TribeGroup, TribeGroupMembership

        tribe = Tribe.objects.create(name="Pulse", slug="pulse", chief=chief)
        group = TribeGroup.objects.create(
            tribe=tribe, name="Readiness", code="pulse.readiness"
        )
        for user in members:
            TribeGroupMembership.objects.create(
                user=user,
                tribe_group=group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        SyncCommand().handle()
        clear_feature_cache()
        return group

    def freighters(self, chief=None, members=()):
        """Supply's Freighters, whose chiefs set and approve prices."""
        # pylint: disable-next=import-outside-toplevel
        from tribes.models import (
            Tribe,
            TribeGroup,
            TribeGroupChief,
            TribeGroupMembership,
        )

        tribe = Tribe.objects.create(name="Supply", slug="supply")
        group = TribeGroup.objects.create(
            tribe=tribe, name="Freighters", code="supply.freighters"
        )
        if chief is not None:
            TribeGroupChief.objects.create(tribe_group=group, user=chief)
        for user in members:
            TribeGroupMembership.objects.create(
                user=user,
                tribe_group=group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        SyncCommand().handle()
        clear_feature_cache()
        return group

    def srp_manager(self, username="srp_manager") -> User:
        user = self.member(username)
        user.user_permissions.add(
            Permission.objects.get(codename="change_shipreimbursementprogram")
        )
        clear_feature_cache()
        return user

    def set_status(self, user, status):
        UserCommunityStatus.objects.update_or_create(
            user=user, defaults={"status": status}
        )
        clear_feature_cache()

    # The flow -----------------------------------------------------------

    def register(self, redirect_uris=None, ip=IP):
        response = self.client.post(
            "/api/agent/oauth/register",
            data=json.dumps(
                {
                    "client_name": "Claude",
                    "redirect_uris": redirect_uris or [self.redirect],
                    "token_endpoint_auth_method": "none",
                    "grant_types": ["authorization_code", "refresh_token"],
                    "response_types": ["code"],
                }
            ),
            content_type="application/json",
            HTTP_X_FORWARDED_FOR=ip,
        )
        return response

    def authorize_params(self, client_id, **overrides):
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": self.redirect,
            "state": "xyz",
            "scope": "pilot",
            "code_challenge": challenge(),
            "code_challenge_method": "S256",
            "resource": oauth.resource(),
        }
        params.update(overrides)
        return {k: v for k, v in params.items() if v is not None}

    def get_code(self, user, scope="pilot", client_id=None, **overrides):
        """Log in, allow on the consent page, return (client_id, code)."""
        client_id = client_id or self.register().json()["client_id"]
        self.client.force_login(user)
        params = self.authorize_params(client_id, scope=scope, **overrides)
        page = self.client.get(
            "/api/agent/oauth/authorize", params, HTTP_X_FORWARDED_FOR=IP
        )
        assert page.status_code == 200, page
        response = self.client.post(
            "/api/agent/oauth/authorize",
            {
                **params,
                "decision": "allow",
                # The consent page's box is the only way to ask for admin.
                **({"admin": "1"} if "admin" in scope.split() else {}),
            },
            HTTP_X_FORWARDED_FOR=IP,
        )
        assert response.status_code == 302, response
        query = parse_qs(urlsplit(response["Location"]).query)
        return client_id, query["code"][0]

    def exchange(self, client_id, code, ip=IP, **overrides):
        data = {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "redirect_uri": self.redirect,
            "code_verifier": VERIFIER,
            "resource": oauth.resource(),
        }
        data.update(overrides)
        data = {k: v for k, v in data.items() if v is not None}
        return self.client.post(
            "/api/agent/oauth/token", data, HTTP_X_FORWARDED_FOR=ip
        )

    def sign_in(self, user, scope="pilot") -> dict:
        # Admin tools need a callback on the pilot's own machine.
        redirect = LOOPBACK if "admin" in scope.split() else self.redirect
        client_id = self.register([redirect]).json()["client_id"]
        client_id, code = self.get_code(
            user, scope=scope, client_id=client_id, redirect_uri=redirect
        )
        self.client.logout()
        response = self.exchange(client_id, code, redirect_uri=redirect)
        assert response.status_code == 200, response.content
        return {**response.json(), "client_id": client_id}

    def call(self, token, method="tools/list", params=None, ip=IP, **extra):
        return self.client.post(
            MCP,
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": method,
                    "params": params or {},
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            HTTP_X_FORWARDED_FOR=ip,
            **extra,
        )

    def tool_names(self, token) -> set[str]:
        response = self.call(token)
        assert response.status_code == 200, response
        return {t["name"] for t in response.json()["result"]["tools"]}

    def call_tool(self, token, name, arguments=None, ip=IP):
        return self.call(
            token,
            "tools/call",
            {"name": name, "arguments": arguments or {}},
            ip=ip,
        )
