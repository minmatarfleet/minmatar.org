"""A tribe team is opened under the name it is listed with (#4094)."""

from unittest import mock

from django.contrib.auth.models import User

from app.test import TestCase
from taskboard.queries import team_detail
from taskboard.teams import Membership
from tribes.models import Tribe, TribeGroup

GROUP_ID = 500


class TribeTeamNameTest(TestCase):
    """The pilot manages two of Industry's three groups; another tribe has
    the same number as the first of them."""

    def setUp(self):
        super().setUp()
        self.pilot = User.objects.create(username="chief")
        self.tribe = Tribe.objects.create(pk=7, name="Industry", slug="ind")
        other = Tribe.objects.create(pk=GROUP_ID, name="Pulse", slug="pulse")
        self.mining = TribeGroup.objects.create(
            pk=GROUP_ID, tribe=self.tribe, name="Mining"
        )
        self.planets = TribeGroup.objects.create(
            pk=501, tribe=self.tribe, name="Planets"
        )
        TribeGroup.objects.create(pk=502, tribe=self.tribe, name="Research")
        TribeGroup.objects.create(pk=503, tribe=other, name="Intel")
        managed = {self.mining.pk, self.planets.pk}
        patcher = mock.patch(
            "taskboard.teams.user_can_manage_group",
            side_effect=lambda user, group: group.pk in managed,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_partly_managed_tribe_keeps_its_own_id_and_name(self):
        (team,) = Membership(self.pilot).tribes
        self.assertEqual(
            ("tribe", self.tribe.pk, "Industry", (500, 501)),
            (team.kind, team.id, team.label, team.group_ids),
        )

    def test_it_opens_under_the_name_it_is_listed_with(self):
        opened = team_detail(self.pilot, "tribe", self.tribe.pk)
        self.assertEqual("Industry", opened["name"])

    def test_a_group_number_opens_no_tribe(self):
        self.assertIsNone(team_detail(self.pilot, "tribe", GROUP_ID))
