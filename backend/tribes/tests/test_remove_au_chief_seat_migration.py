"""Migration 0062 removes the AU chief seat."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, tag

BEFORE = [("tribes", "0061_intel_tribe")]
AFTER = [("tribes", "0062_remove_au_chief_seat")]


@tag("migration")
class RemoveAuChiefSeatMigrationTests(TransactionTestCase):
    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(BEFORE)
        apps = executor.loader.project_state(BEFORE).apps
        user = apps.get_model("auth", "User")
        tribe = apps.get_model("tribes", "Tribe")
        group = apps.get_model("tribes", "TribeGroup")
        seat = apps.get_model("tribes", "TribeGroupChief")
        volunteer = apps.get_model("tribes", "TribeChiefVolunteer")

        self.us = user.objects.create(username="us-chief")
        self.au = user.objects.create(username="au-chief")
        self.au_volunteer = user.objects.create(username="au-volunteer")
        t = tribe.objects.create(name="Mig", slug="mig-au")
        self.group = group.objects.create(tribe=t, name="A", code="mig.au")
        seat.objects.create(
            tribe_group_id=self.group.pk, region="US", user_id=self.us.pk
        )
        seat.objects.create(
            tribe_group_id=self.group.pk, region="AU", user_id=self.au.pk
        )
        self.offer = volunteer.objects.create(
            tribe=t,
            tribe_group=self.group,
            region="AU",
            user_id=self.au_volunteer.pk,
        )
        self.old_offer = volunteer.objects.create(
            tribe=t,
            tribe_group=self.group,
            region="AU",
            user_id=self.au.pk,
            status="declined",
        )
        self.full_group = group.objects.create(
            tribe=t, name="B", code="mig.au-full"
        )
        for region, who in (("US", self.us), ("EU", self.au)):
            seat.objects.create(
                tribe_group_id=self.full_group.pk,
                region=region,
                user_id=who.pk,
            )
        self.full_offer = volunteer.objects.create(
            tribe=t,
            tribe_group=self.full_group,
            region="AU",
            user_id=self.au_volunteer.pk,
        )
        self.eu_offer = volunteer.objects.create(
            tribe=t,
            tribe_group=self.group,
            region="EU",
            user_id=self.us.pk,
        )

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(AFTER)
        self.apps = executor.loader.project_state(AFTER).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_au_chiefs_are_unseated_and_the_others_stay(self):
        seat = self.apps.get_model("tribes", "TribeGroupChief")
        self.assertEqual(
            list(
                seat.objects.filter(tribe_group_id=self.group.pk).values_list(
                    "region", "user_id"
                )
            ),
            [("US", self.us.pk)],
        )

    def test_a_pending_au_offer_moves_to_a_free_seat(self):
        volunteer = self.apps.get_model("tribes", "TribeChiefVolunteer")
        # US is taken, so EU.
        self.assertEqual(volunteer.objects.get(pk=self.offer.pk).region, "EU")
        self.assertEqual(
            volunteer.objects.get(pk=self.eu_offer.pk).region, "EU"
        )

    def test_a_pending_au_offer_closes_when_both_seats_are_filled(self):
        volunteer = self.apps.get_model("tribes", "TribeChiefVolunteer")
        offer = volunteer.objects.get(pk=self.full_offer.pk)
        self.assertEqual((offer.region, offer.status), ("", "closed"))
        self.assertIsNotNone(offer.decided_at)

    def test_decided_au_offers_lose_their_region(self):
        volunteer = self.apps.get_model("tribes", "TribeChiefVolunteer")
        self.assertEqual(
            volunteer.objects.get(pk=self.old_offer.pk).region, ""
        )
