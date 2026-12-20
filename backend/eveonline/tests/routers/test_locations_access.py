"""The locations list shows each caller what they may see, and the staging
and fleet flags only to community members."""

from django.contrib.auth.models import User
from django.test import Client

from app.test import TestCase
from app.testing import auth_headers, make_community_member
from eveonline.models import EveLocation

URL = "/api/eveonline/locations/"


def _location(location_id, name, audience, **flags):
    return EveLocation.objects.create(
        location_id=location_id,
        location_name=name,
        solar_system_id=30002537,
        solar_system_name="Amamake",
        short_name=name[:8],
        audience=audience,
        **flags,
    )


class LocationListAccessTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        _location(
            1,
            "Public Hub",
            EveLocation.AUDIENCE_PUBLIC,
            staging_active=True,
            fleets_active=True,
            market_active=True,
        )
        _location(2, "Alliance Keep", EveLocation.AUDIENCE_ALLIANCE)
        self.outsider = User.objects.create(username="outsider")
        make_community_member(self.user)

    def _rows(self, user=None):
        headers = auth_headers(user) if user else {}
        response = self.client.get(URL, **headers)
        self.assertEqual(response.status_code, 200)
        return {row["location_id"]: row for row in response.json()}

    def test_anonymous_and_outsiders_see_only_public_locations(self):
        self.assertEqual(set(self._rows()), {1})
        self.assertEqual(set(self._rows(self.outsider)), {1})

    def test_staging_and_fleet_flags_are_for_community_members(self):
        for rows in (self._rows(), self._rows(self.outsider)):
            self.assertFalse(rows[1]["staging_active"])
            self.assertFalse(rows[1]["fleets_active"])
            self.assertTrue(rows[1]["market_active"])
        member = self._rows(self.user)
        self.assertTrue(member[1]["staging_active"])
        self.assertTrue(member[1]["fleets_active"])

    def test_members_see_alliance_locations(self):
        self.assertIn(2, self._rows(self.user))
