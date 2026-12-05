import factory
from django.contrib.auth.models import User
from django.db.models import signals

from app.test import TestCase
from eveonline.models import EveCharacter, EvePlayer
from eveonline.tasks import update_players


class UpdatePlayersTests(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def _player(self, username, nickname, character_name, character_id):
        user = User.objects.create(username=username)
        character = EveCharacter.objects.create(
            character_id=character_id,
            character_name=character_name,
            user=user,
        )
        return EvePlayer.objects.create(
            user=user, primary_character=character, nickname=nickname
        )

    def test_renames_to_primary_character_name(self):
        player = self._player("a", "old", "New Name", 9001)
        update_players()
        player.refresh_from_db()
        self.assertEqual("New Name", player.nickname)

    def test_duplicate_nickname_is_skipped_and_others_still_update(self):
        # "holder" already holds the nickname "Taken" and keeps it.
        self._player("holder", "Taken", "Taken", 9002)
        # "clash" would rename to "Taken", which is unique-constrained.
        clash = self._player("clash", "clash-old", "Taken", 9003)
        later = self._player("later", "later-old", "Later Name", 9004)

        update_players()

        clash.refresh_from_db()
        later.refresh_from_db()
        self.assertEqual("clash-old", clash.nickname)
        self.assertEqual("Later Name", later.nickname)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_orphan_player_is_deleted_without_error(self):
        EvePlayer.objects.create(nickname="orphan", user=None)
        update_players()
        self.assertFalse(EvePlayer.objects.filter(nickname="orphan").exists())
