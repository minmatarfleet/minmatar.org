from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import signals
from django.test import Client
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from app.test import TestCase
from app.testing import make_token
from eveonline.models import EveCharacter, EveCorporation
from eveonline.tasks.corporations import refresh_corporation_on_request
from eveonline.tests.member_alliance import member_alliance

URL = "/api/eveonline/corporations/corporations/98726134/refresh"


class CorporationRefreshTestCase(TestCase):
    def setUp(self):
        super().setUp()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        self.client = Client()
        ceo = EveCharacter.objects.create(
            character_id=2001, character_name="Ceo", user=self.user
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=98726134,
            name="Rattini Tribe",
            alliance=member_alliance(),
            ceo=ceo,
        )
        self.director_user = User.objects.create(username="director")
        director = EveCharacter.objects.create(
            character_id=2002,
            character_name="Director",
            user=self.director_user,
        )
        self.corporation.directors.add(director)
        self.member_user = User.objects.create(username="member")
        cache.clear()
        self.addCleanup(cache.clear)

    def post(self, user, url=URL):
        return self.client.post(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        )

    @patch.object(refresh_corporation_on_request, "apply_async")
    def test_ceo_queues_a_refresh(self, queue):
        response = self.post(self.user)
        self.assertEqual(200, response.status_code)
        self.assertEqual(
            {"queued": True, "esi_refreshed_at": None}, response.json()
        )
        queue.assert_called_once_with(args=[98726134])

    def test_no_refresh_is_queued_inside_the_cooldown(self):
        # A director's refresh ran on a worker a moment ago.
        refresh_corporation_on_request.push_request(
            called_directly=False,
            id="refresh-1",
            delivery_info={"routing_key": "eveonline"},
        )
        try:
            with patch(
                "eveonline.tasks.corporations.update_corporation"
            ) as update:
                refresh_corporation_on_request(98726134)
            update.assert_called_once_with(98726134)
        finally:
            refresh_corporation_on_request.pop_request()

        with patch.object(
            refresh_corporation_on_request, "apply_async"
        ) as queue:
            response = self.post(self.director_user)
        self.assertEqual(200, response.status_code)
        self.assertEqual(
            {"queued": False, "esi_refreshed_at": None}, response.json()
        )
        queue.assert_not_called()

    def test_refresh_is_queued_again_after_the_cooldown(self):
        with patch.object(
            refresh_corporation_on_request, "apply_async"
        ) as queue:
            with patch("eveonline.tasks.corporations.update_corporation"):
                refresh_corporation_on_request.push_request(
                    called_directly=False,
                    id="refresh-1",
                    delivery_info={"routing_key": "eveonline"},
                )
                try:
                    refresh_corporation_on_request(98726134)
                finally:
                    refresh_corporation_on_request.pop_request()
            cache.delete(
                refresh_corporation_on_request.call_key(
                    "task-cooldown", (98726134,), {}
                )
            )
            response = self.post(self.user)
        self.assertTrue(response.json()["queued"])
        queue.assert_called_once_with(args=[98726134])

    @patch.object(refresh_corporation_on_request, "apply_async")
    def test_director_queues_a_refresh(self, queue):
        self.assertEqual(200, self.post(self.director_user).status_code)
        queue.assert_called_once_with(args=[98726134])

    @patch.object(refresh_corporation_on_request, "apply_async")
    def test_other_pilots_are_refused(self, queue):
        response = self.post(self.member_user)
        self.assertEqual(403, response.status_code)
        queue.assert_not_called()

    @patch.object(refresh_corporation_on_request, "apply_async")
    def test_unknown_corporation_is_404(self, queue):
        response = self.post(
            self.user,
            url="/api/eveonline/corporations/corporations/1/refresh",
        )
        self.assertEqual(404, response.status_code)
        queue.assert_not_called()

    def test_needs_a_signed_in_pilot(self):
        self.assertEqual(401, self.client.post(URL).status_code)

    def get(self, user):
        return self.client.get(
            URL, HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        )

    def test_ceo_sees_when_esi_last_read_the_corporation(self):
        self.assertEqual(
            {"esi_refreshed_at": None}, self.get(self.user).json()
        )
        read_at = timezone.now() - timedelta(hours=2)
        EveCorporation.objects.filter(pk=self.corporation.pk).update(
            esi_refreshed_at=read_at
        )
        response = self.get(self.director_user)
        self.assertEqual(200, response.status_code)
        self.assertAlmostEqual(
            read_at,
            parse_datetime(response.json()["esi_refreshed_at"]),
            delta=timedelta(milliseconds=1),
        )

    def test_other_pilots_cannot_see_the_refresh_time(self):
        self.assertEqual(403, self.get(self.member_user).status_code)
