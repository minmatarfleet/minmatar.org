# pylint: disable=protected-access
"""Re-sync characters from ESI from the admin (#3014)."""

from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory

from app.test import TestCase
from eveonline.admin import resync_characters_action
from eveonline.models import EveCharacter


class ResyncCharactersActionTest(TestCase):
    def test_queues_one_update_per_selected_character(self):
        for character_id in (701, 702):
            EveCharacter.objects.create(
                character_id=character_id,
                character_name=f"Pilot {character_id}",
            )
        request = RequestFactory().post("/admin/")
        request.user = User(username="root", is_superuser=True, is_staff=True)
        request.session = {}
        request._messages = FallbackStorage(request)
        model_admin = admin.site.get_model_admin(EveCharacter)
        with patch(
            "eveonline.tasks.characters.update_character.delay"
        ) as delay:
            resync_characters_action(
                model_admin,
                request,
                EveCharacter.objects.order_by("character_id"),
            )
        self.assertEqual(
            [call.args[0] for call in delay.call_args_list], [701, 702]
        )
        self.assertIn(resync_characters_action, model_admin.actions)
