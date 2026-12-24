"""GET /api/assistants/ask/{tool}: when Admin offers "Ask Claude" (#3844)."""

from datetime import timedelta

from django.utils import timezone

from agent_access.models import (
    AgentArea,
    AgentAreaSwitch,
    AgentGrant,
    AgentOAuthClient,
    AgentPilotSettings,
)

from app.testing import auth_headers

from .pilot_helpers import LOOPBACK, REDIRECT, PilotTestCase

OFF = {"available": False, "connected": False}


class AssistantAskTests(PilotTestCase):
    def setUp(self):
        super().setUp()
        self.chief = self.member("chief")
        self.freighters(chief=self.chief)
        AgentAreaSwitch.objects.update_or_create(
            area=AgentArea.FREIGHT,
            defaults={"enabled": True, "changes": True},
        )

    def ask(self, user, tool="change_freight"):
        response = self.client.get(
            f"/api/assistants/ask/{tool}", **auth_headers(user)
        )
        self.assertEqual(200, response.status_code)
        return response.json()

    def connect(self, user, redirect_uri=REDIRECT, **grant):
        client = AgentOAuthClient.objects.create(
            client_id=f"client-{AgentOAuthClient.objects.count()}",
            name="Claude",
            redirect_uris=[redirect_uri],
        )
        return AgentGrant.objects.create(
            **{
                "user": user,
                "client": client,
                "scope": "pilot",
                "expires_at": timezone.now() + timedelta(days=30),
                **grant,
            }
        )

    def test_a_chief_can_ask_before_and_after_connecting(self):
        self.assertEqual(
            {"available": True, "connected": False}, self.ask(self.chief)
        )
        self.connect(self.chief)
        self.assertEqual(
            {"available": True, "connected": True}, self.ask(self.chief)
        )

    def test_only_claude_that_opens_from_a_link_counts_as_connected(self):
        self.connect(self.chief, LOOPBACK)
        self.connect(self.chief, "https://chatgpt.com/connector/oauth/x")
        self.connect(self.chief, "https://claude.ai.example.com/callback")
        self.connect(self.chief, revoked_at=timezone.now())
        self.connect(self.chief, expires_at=timezone.now())
        self.connect(self.member("someone_else"))
        self.assertFalse(self.ask(self.chief)["connected"])

    def test_nothing_to_ask_while_the_area_only_reads(self):
        self.connect(self.chief)
        AgentAreaSwitch.objects.update(changes=False)
        self.assertEqual(OFF, self.ask(self.chief))

    def test_nothing_to_ask_without_the_right_or_the_tool(self):
        pilot = self.member()
        self.connect(pilot)
        self.assertEqual(OFF, self.ask(pilot))
        self.assertEqual(OFF, self.ask(self.chief, "no_such_tool"))

    def test_nothing_to_ask_when_assistants_are_off_or_not_for_you(self):
        # A guest has no `agent.mcp.use`, so couldn't connect either.
        self.assertEqual(OFF, self.ask(self.guest()))
        AgentPilotSettings.objects.update(enabled=False)
        self.assertEqual(OFF, self.ask(self.chief))

    def test_signed_out_is_refused(self):
        response = self.client.get("/api/assistants/ask/change_freight")
        self.assertEqual(401, response.status_code)
