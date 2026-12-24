"""The Readiness chief's doctrine and fitting tools, end to end over MCP.

Who is offered them is in `test_pilot_permissions.PERMISSIONS`; this is what
they do. Change requests are proposed through the website's own endpoint, so
the tools review exactly what the review queue shows.
"""

from django.contrib.auth.models import User
from django.test import Client

from app.testing import make_token
from fittings.models import (
    DOCTRINE_TYPE_STRATEGIC,
    EveDoctrine,
    EveDoctrineFitting,
    EveFitting,
)
from fittings.tests_change_request_api import EFT, NEW_EFT, seed_module_types
from groups.helpers.feature_access import clear_feature_cache
from users.helpers import add_user_permission

from .pilot_helpers import PilotTestCase


class FittingToolsTest(PilotTestCase):
    def setUp(self):
        super().setUp()
        seed_module_types("Damage Control II", "Small Armor Repairer II")
        self.fitting = EveFitting.objects.create(
            name="Rifter Fit", eft_format=EFT, ship_id=587, description="old"
        )
        self.doctrine = EveDoctrine.objects.create(
            name="Strat", type=DOCTRINE_TYPE_STRATEGIC, description="d"
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=self.fitting, role="primary"
        )
        self.chief = self.member("chief")
        self.readiness_tribe(chief=self.chief)
        self.token = self.sign_in(self.chief)["access_token"]

    def tool(self, name, arguments=None):
        result = self.call_tool(self.token, name, arguments).json()["result"]
        return result

    def propose(self):
        """A pilot proposes a new EFT on the website: a pending request."""
        proposer = User.objects.create(username="proposer")
        add_user_permission(proposer, "change_doctrine_fitting_strategic")
        clear_feature_cache()
        response = Client().post(
            f"/api/fittings/{self.fitting.id}/change-requests",
            {
                "eft_format": NEW_EFT,
                "description": "new",
                "tags": [],
                "preview": False,
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(proposer)}",
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()["request"]["id"]

    def test_reads_doctrines_and_fittings(self):
        listed = self.tool("list_doctrines")
        self.assertFalse(listed["isError"], listed)
        self.assertEqual(
            [
                {
                    "id": self.doctrine.id,
                    "name": "Strat",
                    "type": DOCTRINE_TYPE_STRATEGIC,
                    "updated_at": listed["structuredContent"]["doctrines"][0][
                        "updated_at"
                    ],
                    "fittings": {
                        "primary": [
                            {"id": self.fitting.id, "name": "Rifter Fit"}
                        ]
                    },
                }
            ],
            listed["structuredContent"]["doctrines"],
        )

        doctrine = self.tool("get_doctrine", {"doctrine_id": self.doctrine.id})
        self.assertEqual(
            EFT,
            doctrine["structuredContent"]["primary_fittings"][0]["eft_format"],
        )
        fitting = self.tool("get_fitting", {"fitting_id": self.fitting.id})
        self.assertEqual(EFT, fitting["structuredContent"]["eft_format"])

    def test_a_missing_doctrine_or_fitting_is_an_error_not_a_crash(self):
        for name, args in (
            ("get_doctrine", {"doctrine_id": 99999}),
            ("get_fitting", {"fitting_id": 99999}),
        ):
            with self.subTest(name):
                reply = self.tool(name, args)
                self.assertTrue(reply["isError"])
                self.assertIn("not found", reply["content"][0]["text"].lower())

    def test_approving_a_change_makes_it_live(self):
        request_id = self.propose()
        queue = self.tool("list_change_requests")
        pending = queue["structuredContent"]["change_requests"]
        self.assertEqual([request_id], [row["id"] for row in pending])
        self.assertTrue(pending[0]["can_review"])

        approved = self.tool(
            "review_change_request",
            {
                "kind": "fitting",
                "request_id": request_id,
                "action": "approve",
                "review_note": "ok",
            },
        )
        self.assertFalse(approved["isError"], approved)
        self.assertEqual("approved", approved["structuredContent"]["status"])
        self.fitting.refresh_from_db()
        self.assertEqual(NEW_EFT, self.fitting.eft_format)
        self.assertEqual(
            [],
            self.tool("list_change_requests")["structuredContent"][
                "change_requests"
            ],
        )

        again = self.tool(
            "review_change_request",
            {"kind": "fitting", "request_id": request_id, "action": "reject"},
        )
        self.assertTrue(again["isError"])

    def test_rejecting_leaves_the_fitting_as_it_was(self):
        request_id = self.propose()
        rejected = self.tool(
            "review_change_request",
            {"kind": "fitting", "request_id": request_id, "action": "reject"},
        )
        self.assertEqual("rejected", rejected["structuredContent"]["status"])
        self.fitting.refresh_from_db()
        self.assertEqual(EFT, self.fitting.eft_format)

    def test_unknown_request_and_actions_outside_the_schema(self):
        missing = self.tool(
            "review_change_request",
            {"kind": "fitting", "request_id": 99999, "action": "approve"},
        )
        self.assertTrue(missing["isError"])
        self.assertEqual(
            "Change request not found", missing["content"][0]["text"]
        )

        cancel = self.call_tool(
            self.token,
            "review_change_request",
            {"kind": "fitting", "request_id": 1, "action": "cancel"},
        ).json()
        self.assertEqual(
            "action must be one of approve, reject", cancel["error"]["message"]
        )

    def test_only_tags_and_reviews_say_they_write(self):
        listed = self.call(self.token).json()["result"]["tools"]
        hints = {
            tool["name"]: (
                tool["annotations"]["readOnlyHint"],
                tool["annotations"]["destructiveHint"],
            )
            for tool in listed
            if tool["name"]
            in {
                "list_doctrines",
                "get_doctrine",
                "get_fitting",
                "list_change_requests",
                "list_fittings",
                "review_change_request",
                "set_fitting_tags",
            }
        }
        self.assertEqual(
            {
                "list_doctrines": (True, False),
                "get_doctrine": (True, False),
                "get_fitting": (True, False),
                "list_change_requests": (True, False),
                "list_fittings": (True, False),
                "review_change_request": (False, True),
                "set_fitting_tags": (False, True),
            },
            hints,
        )
