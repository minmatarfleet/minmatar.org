"""Pilots, groups and logins for the dual citizen tests. All made up."""

from django.contrib.auth.models import User
from esi.models import Token

from app.test import TestCase
from app.testing import auth_headers
from discord.models import DiscordUser
from dual_citizens.helpers import flag_pilot
from dual_citizens.models import DualCitizenFlag
from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from eveonline.scopes import TokenType, add_scopes
from eveonline.tests.routers.test_characters import (
    disconnect_character_signals,
)

OUR_CORP = 98000001
ASSOCIATE_CORP = 98000002
OTHER_CORP = 98000003
NPC_CORP = 1000167
OTHER_ALLIANCE = 99000001


class DualCitizenTestCase(TestCase):
    def setUp(self):
        disconnect_character_signals()
        super().setUp()
        self.headers = auth_headers(self.user)
        self.alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID, name="Minmatar Fleet"
        )
        associates = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
            name="Associates",
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=OUR_CORP, name="Test Corp", alliance=self.alliance
        )
        EveCorporation.objects.create(
            corporation_id=ASSOCIATE_CORP, name="Builders", alliance=associates
        )
        DiscordUser.objects.create(
            id=1001, discord_tag="pilot", user=self.user
        )
        self.main = self.make_pilot(self.user, 1, "Member Pilot", OUR_CORP)
        set_primary_character(self.user, self.main)

    def make_pilot(
        self, user, character_id, name, corporation_id, *, alliance_id=None
    ):
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            corporation_id=corporation_id,
            alliance_id=alliance_id,
            user=user,
        )

    def make_other(self, user=None, character_id=2, name="Kell Varo"):
        return self.make_pilot(
            user or self.user,
            character_id,
            name,
            OTHER_CORP,
            alliance_id=OTHER_ALLIANCE,
        )

    def make_user(self, username, discord_id):
        user = User.objects.create_user(username=username)
        DiscordUser.objects.create(
            id=discord_id, discord_tag=username, user=user
        )
        return user

    def login(self, character_id, name, level=TokenType.PUBLIC, user=None):
        token = Token.objects.create(
            user=user or self.user,
            character_id=character_id,
            character_name=name,
            character_owner_hash=f"owner {character_id}",
        )
        add_scopes(level, token)
        return token

    def flag(self, user=None, **values):
        return flag_pilot(
            user or self.user, DualCitizenFlag.Source.LEADER, **values
        )
