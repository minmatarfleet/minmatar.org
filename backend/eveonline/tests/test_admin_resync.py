# pylint: disable=protected-access
"""Re-sync characters from ESI from the admin (#3014)."""

from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import Permission, User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory

from app.test import TestCase
from eveonline.admin import resync_characters_action
from eveonline.models import EveCharacter


def _admin_request():
    request = RequestFactory().post("/admin/")
    request.user = User(username="root", is_superuser=True, is_staff=True)
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


def _run(request, queryset):
    model_admin = admin.site.get_model_admin(EveCharacter)
    with patch(
        "eveonline.tasks.characters.update_character.apply_async"
    ) as apply_async:
        resync_characters_action(model_admin, request, queryset)
    return apply_async


def _message(request):
    return [str(m) for m in request._messages][-1]


class ResyncCharactersActionTest(TestCase):
    def test_queues_one_update_per_selected_character_past_dedupe(self):
        for character_id in (701, 702):
            EveCharacter.objects.create(
                character_id=character_id,
                character_name=f"Pilot {character_id}",
            )
        request = _admin_request()
        apply_async = _run(
            request, EveCharacter.objects.order_by("character_id")
        )
        self.assertEqual(
            [call.kwargs for call in apply_async.call_args_list],
            [
                {"args": [701], "dedupe": False},
                {"args": [702], "dedupe": False},
            ],
        )
        self.assertEqual(
            _message(request), "Queued an ESI re-sync for 2 character(s)."
        )
        self.assertIn(
            resync_characters_action,
            admin.site.get_model_admin(EveCharacter).actions,
        )

    def test_says_first_n_only_when_more_were_selected(self):
        EveCharacter.objects.bulk_create(
            EveCharacter(character_id=1000 + i, character_name=f"P{i}")
            for i in range(3)
        )
        with patch("eveonline.admin.RESYNC_LIMIT", 3):
            request = _admin_request()
            _run(request, EveCharacter.objects.all())
            self.assertEqual(
                _message(request), "Queued an ESI re-sync for 3 character(s)."
            )
            EveCharacter.objects.create(character_id=2000, character_name="X")
            request = _admin_request()
            apply_async = _run(request, EveCharacter.objects.all())
        self.assertEqual(apply_async.call_count, 3)
        self.assertEqual(
            _message(request),
            "Queued an ESI re-sync for 3 character(s) (the first 3).",
        )

    def test_hidden_from_view_only_staff(self):
        viewer = User.objects.create_user("viewer", is_staff=True)
        viewer.user_permissions.add(
            Permission.objects.get(codename="view_evecharacter")
        )
        request = RequestFactory().get("/admin/eveonline/evecharacter/")
        request.user = viewer
        model_admin = admin.site.get_model_admin(EveCharacter)
        self.assertNotIn(
            "resync_characters_action", model_admin.get_actions(request)
        )
        request.user = User(username="root", is_superuser=True, is_staff=True)
        self.assertIn(
            "resync_characters_action", model_admin.get_actions(request)
        )
