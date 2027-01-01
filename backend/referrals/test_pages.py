"""Account > Referrals: each shared page by name, for those who may see it."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from battlereports.models import BattleReport, BattleReportVisibility
from campaigns.models import Campaign
from fittings.models import EveFitting
from fleets.models import EveFleet
from intel.models import IntelReport
from posts.models import EvePost
from referrals.models import ReferralClick
from referrals.pages import PAGE_KINDS

BASE_URL = "/api/referrals"
SECRET = "frontend-secret"


class SharedPagesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.other = User.objects.create(username="other")

    def click(self, page, visitors=1):
        for visitor in range(visitors):
            ReferralClick.objects.create(
                page=page, user=self.user, identifier=f"visitor-{visitor}"
            )

    def stats(self):
        response = Client().get(
            f"{BASE_URL}/stats", HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(200, response.status_code)
        return response.json()

    def only(self):
        (row,) = self.stats()
        return row["name"], row["kind"], row["title"]

    def test_fits_are_listed_one_by_one_with_the_most_viewed_first(self):
        fits = [
            EveFitting.objects.create(
                name=name, ship_id=587, description="", eft_format=eft
            )
            for name, eft in [
                ("[FL33T] AC Rifter", "[Rifter, AC Rifter]"),
                ("[FL33T] Arty Rifter", "[Rifter, Arty Rifter]"),
            ]
        ]
        self.click(f"/ships/fittings/normal/{fits[0].pk}/", 1)
        self.click(f"/ships/fittings/normal/{fits[1].pk}/", 3)

        self.assertEqual(
            [("fit", fits[1].name, 3), ("fit", fits[0].name, 1)],
            [(r["kind"], r["title"], r["referrals"]) for r in self.stats()],
        )

    def test_the_least_viewed_pages_are_counted_together(self):
        with patch("referrals.router.MAX_LISTED_PAGES", 1):
            self.click("fitting.list", visitors=3)
            self.click("market", visitors=2)
            self.click("/dscan/gone/", visitors=1)
            rows = self.stats()
        self.assertEqual(
            [("fitting.list", None, 3), ("", "more", 3)],
            [(r["name"], r["kind"], r["referrals"]) for r in rows],
        )

    def test_naming_fits_and_reports_costs_one_query_a_kind(self):
        def queries(first, count):
            for number in range(first, first + count):
                self.click(f"/ships/fittings/normal/{number + 1}/")
                self.click(f"/brs/report-{number}/")
            with CaptureQueriesContext(connection) as captured:
                self.stats()
            return len(captured)

        self.assertEqual(queries(0, 2), queries(2, 6))

    def test_old_counts_keep_their_page_name(self):
        self.click("fitting.list", 2)
        self.click("/voice/")

        rows = self.stats()
        self.assertEqual(
            [("fitting.list", None, 2), ("/voice/", None, 1)],
            [(r["name"], r["kind"], r["referrals"]) for r in rows],
        )

    def test_a_deleted_page_keeps_its_views_without_a_name(self):
        self.click("/ships/fittings/normal/999999/")
        self.assertEqual(("", "fit", None), self.only())

    def test_a_members_only_report_is_not_named_to_an_outsider(self):
        report = BattleReport.objects.create(
            title="Secret brawl",
            created_by=self.other,
            visibility=BattleReportVisibility.PUBLIC,
        )
        self.click(f"/brs/{report.slug}/")
        self.assertEqual("Secret brawl", self.only()[2])

        report.visibility = BattleReportVisibility.MEMBERS
        report.save()
        self.assertEqual(("", "battle_report", None), self.only())

    def test_a_report_without_a_title_still_links(self):
        report = BattleReport.objects.create(
            created_by=self.other, visibility=BattleReportVisibility.PUBLIC
        )
        page = f"/brs/{report.slug}/"
        self.click(page)
        self.assertEqual((page, "battle_report", None), self.only())

    def test_a_private_fleet_is_named_only_to_its_guests(self):
        fleet = EveFleet.objects.create(
            created_by=self.user,
            start_time=timezone.now(),
            type="strategic",
            objective="Hit the Fortizar",
            invite_only=True,
        )
        self.click(f"/fleets/history/{fleet.pk}/")
        self.assertEqual("Hit the Fortizar", self.only()[2])

        fleet.created_by = self.other
        fleet.save()
        self.assertEqual(("", "fleet", None), self.only())

    def test_a_hidden_campaigns_address_is_not_given_away(self):
        campaign = Campaign.objects.create(
            name="Operation Rust",
            slug="operation-rust",
            status="active",
            start_at=timezone.now(),
            end_at=timezone.now(),
        )
        self.click("/campaigns/operation-rust/")
        self.assertEqual("Operation Rust", self.only()[2])

        campaign.undisclosed = True
        campaign.save()
        self.assertEqual(("", "campaign", None), self.only())

    def test_a_draft_post_is_named_only_to_its_author(self):
        post = EvePost.objects.create(
            title="Draft news", slug="draft", state="draft", user=self.user
        )
        self.click(f"/alliance/propaganda/{post.pk}/")
        self.assertEqual("Draft news", self.only()[2])

        post.user = self.other
        post.save()
        self.assertEqual(("", "post", None), self.only())

    def test_a_scan_is_named_only_to_those_who_view_intel(self):
        report = IntelReport.objects.create(
            kind="dscan", system_name="Amamake", raw="x"
        )
        self.click(f"/dscan/{report.public_id}/")
        self.assertEqual(("", "dscan", None), self.only())

        self.make_superuser()
        self.assertEqual("Amamake", self.only()[2])

    def test_every_kind_of_page_answers_for_one_that_is_gone(self):
        pages = {
            "/ships/fittings/normal/999999/": "fit",
            "/ships/doctrines/999999/": "doctrine",
            "/alliance/propaganda/999999/": "post",
            "/alliance/corporations/no-such-corp/": "corporation",
            "/alliance/tribes/999999/": "tribe",
            "/alliance/tribes/1/999999/": "tribe_group",
            "/alliance/pilots/999999/": "pilot",
            "/campaigns/no-such-campaign/": "campaign",
            "/brs/nothing/": "battle_report",
            "/dscan/nothing/": "dscan",
            "/fleets/upcoming/999999/": "fleet",
            "/learning/certificates/nothing/": "certificate",
            "/industry/products/999999/": "product",
            "/structures/999999/": "structure",
            "/universe/affiliations/alliance/999999/": "standing",
            "/intel/affiliations/alliance/999999/": "standing",
            "/intel/capitals/999999/": "capitals",
        }
        for page in pages:
            self.click(page)
        self.make_superuser()

        rows = self.stats()

        self.assertEqual(
            sorted(pages.values()), sorted(r["kind"] for r in rows)
        )
        self.assertEqual({("", None)}, {(r["name"], r["title"]) for r in rows})
        self.assertEqual(
            {kind.kind for kind in PAGE_KINDS}, set(pages.values())
        )

    @override_settings(SHARED_SECRET=SECRET)
    def test_a_long_address_is_recorded_and_a_longer_one_refused(self):
        def record(page):
            return (
                Client()
                .post(
                    BASE_URL,
                    {
                        "page": page,
                        "user_id": self.user.id,
                        "client_ip": "192.168.0.1",
                    },
                    content_type="application/json",
                    headers={"X-Shared-Secret": SECRET},
                )
                .status_code
            )

        self.assertEqual(201, record("/campaigns/" + "a" * 100 + "/"))
        self.assertEqual(422, record("/" + "a" * 255))
        self.assertEqual(1, ReferralClick.objects.count())
