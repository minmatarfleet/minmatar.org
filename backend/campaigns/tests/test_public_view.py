"""The public campaign page: anyone, signed out included, reads a disclosed
campaign's Overview and Battles tabs. Everything else stays behind the
``campaigns.view`` feature, and an undisclosed campaign shows none of it.
"""

from django.contrib.auth.models import User
from django.test import Client, TestCase

from campaigns.models import CampaignParty, CampaignStatus, PartySide
from campaigns.tests.helpers import auth_headers, make_campaign

BASE = "/api/campaigns"
# Every sub-resource the Overview and Battles tabs don't read.
CLOSED = [
    "/now",
    "/week",
    "/orders",
    "/systems",
    "/fleets",
    "/leaderboard",
    "/leaderboard/corporations",
    "/killmails",
    "/sites",
    "/timeline",
    "/awards",
    "/roster",
]


class PublicCampaignTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign(
            description_md="Hold Kamela through the winter.",
            commander_order_text="Undock at 18:00",
            destruction_enabled=True,
        )
        CampaignParty.objects.create(
            campaign=self.campaign,
            side=PartySide.ENEMY,
            alliance_id=1988009451,
            name="Curatores Veritatis Alliance",
            ticker="CVA",
        )
        self.outsider = User.objects.create(username="outsider")
        self.viewers = (
            ("signed out", {}),
            ("no feature", auth_headers(self.outsider)),
        )

    def test_detail_carries_the_overview(self):
        for label, headers in self.viewers:
            body = self.client.get(
                f"{BASE}/{self.campaign.slug}", **headers
            ).json()
            self.assertTrue(body["redacted"], label)
            self.assertFalse(body["undisclosed"], label)
            # The Overview fetches its posts by the campaign's id.
            self.assertEqual(body["id"], self.campaign.id, label)
            self.assertEqual(
                body["description_md"],
                "Hold Kamela through the winter.",
                label,
            )
            self.assertEqual(
                [party["ticker"] for party in body["parties"]], ["CVA"], label
            )
            self.assertTrue(body["features"]["destruction"], label)

    def test_detail_leaves_out_the_alliance_plans(self):
        body = self.client.get(f"{BASE}/{self.campaign.slug}").json()
        self.assertEqual(body["systems"], [])
        self.assertEqual(body["structures"], [])
        self.assertEqual(body["fittings"], [])
        self.assertEqual(body["commander_order_text"], "")
        # The schema fills the totals in with zeros; none is counted.
        self.assertFalse(any(body["totals"].values()))

    def test_war_and_battles_are_public(self):
        for label, headers in self.viewers:
            for path in ("/war", "/battles"):
                response = self.client.get(
                    f"{BASE}/{self.campaign.slug}{path}", **headers
                )
                self.assertEqual(response.status_code, 200, f"{label} {path}")
            war = self.client.get(
                f"{BASE}/{self.campaign.slug}/war", **headers
            ).json()
            self.assertFalse(war["can_add_report"], label)

    def test_every_other_sub_resource_stays_closed(self):
        for label, headers in self.viewers:
            for path in CLOSED:
                response = self.client.get(
                    f"{BASE}/{self.campaign.slug}{path}", **headers
                )
                self.assertEqual(response.status_code, 403, f"{label} {path}")

    def test_adding_a_battle_report_still_needs_a_role(self):
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/battles/reports",
            data={"url": "https://br.evetools.org/br/abc"},
            content_type="application/json",
            **auth_headers(self.outsider),
        )
        self.assertEqual(response.status_code, 403)

    def test_an_undisclosed_campaign_shows_none_of_it(self):
        self.campaign.undisclosed = True
        self.campaign.save()
        for label, headers in self.viewers:
            for key in (self.campaign.slug, self.campaign.public_key):
                for path in ("/war", "/battles", "/battles/stats"):
                    response = self.client.get(
                        f"{BASE}/{key}{path}", **headers
                    )
                    self.assertEqual(
                        response.status_code, 404, f"{label} {key}{path}"
                    )
            body = self.client.get(
                f"{BASE}/{self.campaign.public_key}", **headers
            ).json()
            self.assertNotEqual(body.get("name"), self.campaign.name, label)
            self.assertEqual(body.get("description_md", ""), "", label)
            self.assertEqual(body.get("parties", []), [], label)

    def test_a_draft_stays_hidden(self):
        self.campaign.status = CampaignStatus.DRAFT
        self.campaign.save()
        for path in ("", "/war", "/battles", "/battles/stats"):
            response = self.client.get(f"{BASE}/{self.campaign.slug}{path}")
            self.assertEqual(response.status_code, 404, path)

    def test_the_addresses_anyone_may_open(self):
        make_campaign(
            slug="hidden-war",
            short_code="HID",
            name="Hidden",
            undisclosed=True,
        )
        make_campaign(
            slug="drafted-war",
            short_code="DRA",
            name="Drafted",
            status=CampaignStatus.DRAFT,
        )
        make_campaign(slug="open-war", short_code="OPE", name="Open")
        with self.assertNumQueries(1):
            response = self.client.get(f"{BASE}/disclosed")
        self.assertEqual(200, response.status_code)
        self.assertCountEqual(
            [{"slug": self.campaign.slug}, {"slug": "open-war"}],
            response.json(),
        )
