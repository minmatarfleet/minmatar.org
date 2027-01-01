"""The EVE login that links a dual citizen character."""

from importlib import import_module
from unittest.mock import patch

from django.http import HttpRequest, HttpResponse
from django.test import RequestFactory
from esi.models import Token

from dual_citizens.helpers import active_flag, link_character, stays_public
from dual_citizens.tests.helpers import (
    OTHER_ALLIANCE,
    OTHER_CORP,
    OUR_CORP,
    DualCitizenTestCase,
)
from eveonline.client import EsiResponse
from eveonline.endpoints.characters._helpers import (
    ESI_ADD_READY_SESSION_KEY,
    handle_add_character_esi_callback,
)
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter
from eveonline.scopes import TokenType, scopes_for

# The package exports the view under the module's own name.
add = import_module("eveonline.endpoints.characters.add_character")

LOGIN = "dual_citizens.login"


class DualCitizenLoginTestCase(DualCitizenTestCase):
    def callback(self, token, level=TokenType.PUBLIC, dual_citizen=True):
        request = HttpRequest()
        request.user = self.user
        request.session = self.client.session
        request.session["redirect_url"] = "/account/"
        return handle_add_character_esi_callback(
            request, token, level, dual_citizen
        ).url

    def esi(self, **data):
        """EVE's own answer about the character, in place of our row."""
        client = patch(f"{LOGIN}.esi_public").start()
        patch(f"{LOGIN}.live_esi_allowed", return_value=True).start()
        self.addCleanup(patch.stopall)
        client.return_value.get_character_affiliations.return_value = (
            EsiResponse(
                response_code=200 if data else 502,
                data=[data] if data else None,
            )
        )

    def linked(self):
        return active_flag(self.user).linked_character

    def asked_scopes(self, **params):
        """What the add-character page asks EVE for."""
        with patch.object(add, "token_required") as token_required:
            token_required.return_value = lambda view: (
                lambda request: HttpResponse()
            )
            request = RequestFactory().get("/")
            request.user = self.user
            request.session = self.client.session
            # Signed in on this host already, as after the first step.
            request.session[ESI_ADD_READY_SESSION_KEY] = True
            add.add_character(
                request, "/", account_user_id=self.user.id, **params
            )
        return token_required.call_args.kwargs["scopes"]

    def test_a_new_character_is_linked_with_public_scopes(self):
        self.flag()
        url = self.callback(self.login(2, "Kell Varo"))
        self.assertEqual("/account/?dual_citizen=linked", url)
        character = EveCharacter.objects.get(character_id=2)
        self.assertEqual(character, self.linked())
        self.assertEqual("Public", character.esi_token_level)
        self.assertEqual(self.main, user_primary_character(self.user))

    def test_it_never_becomes_the_first_main(self):
        player = self.user.eveplayer
        player.primary_character = None
        player.save()
        self.flag()
        self.callback(self.login(2, "Kell Varo"))
        self.assertIsNotNone(self.linked())
        self.assertIsNone(user_primary_character(self.user))

    def test_a_character_of_ours_is_refused_and_not_added(self):
        self.flag()
        self.esi(corporation_id=OUR_CORP)
        url = self.callback(self.login(7, "Torvin Hale"))
        self.assertEqual(
            "/account/?error=dual_citizen_ours&character=Torvin+Hale", url
        )
        self.assertFalse(EveCharacter.objects.filter(character_id=7).exists())
        self.assertFalse(Token.objects.filter(character_id=7).exists())

    def test_our_own_main_keeps_its_login_when_refused(self):
        wide = self.login(1, "Member Pilot", TokenType.BASIC)
        EveCharacter.objects.filter(pk=self.main.pk).update(
            token=wide, esi_token_level="Basic"
        )
        self.flag()
        self.assertIn("ours", self.callback(self.login(1, "Member Pilot")))
        self.main.refresh_from_db()
        self.assertEqual(wide, self.main.token)

    def test_eve_not_answering_asks_to_try_again(self):
        self.flag()
        self.esi()
        url = self.callback(self.login(2, "Kell Varo"))
        self.assertEqual("/account/?error=dual_citizen_not_checked", url)
        self.assertIsNone(self.linked())

    def test_eve_wins_over_our_older_row(self):
        """They left us today, and our row still says they're here."""
        self.make_pilot(
            self.user,
            2,
            "Kell Varo",
            OUR_CORP,
            alliance_id=self.alliance.alliance_id,
        )
        self.flag()
        self.esi(corporation_id=OTHER_CORP, alliance_id=OTHER_ALLIANCE)
        self.assertIn("linked", self.callback(self.login(2, "Kell Varo")))

    def test_a_flag_lifted_while_logging_in_adds_nothing(self):
        url = self.callback(self.login(2, "Kell Varo"))
        self.assertEqual("/account/?dual_citizen=off", url)
        self.assertFalse(EveCharacter.objects.filter(character_id=2).exists())

    def test_a_working_wider_login_is_kept(self):
        wide = self.login(2, "Kell Varo", TokenType.BASIC)
        other = self.make_other()
        EveCharacter.objects.filter(pk=other.pk).update(
            token=wide, esi_token_level="Basic", esi_scope_groups=["Basic"]
        )
        self.flag()
        self.callback(self.login(2, "Kell Varo"))
        other.refresh_from_db()
        self.assertEqual(other, self.linked())
        self.assertEqual((wide, "Basic"), (other.token, other.esi_token_level))

    def test_a_dead_wider_login_starts_over_public(self):
        dead = self.login(2, "Kell Varo", TokenType.BASIC)
        other = self.make_other()
        EveCharacter.objects.filter(pk=other.pk).update(
            token=dead,
            esi_token_level="Basic",
            esi_scope_groups=["Basic", "Market"],
            esi_suspended=True,
        )
        self.flag()
        fresh = self.login(2, "Kell Varo")
        self.callback(fresh)
        other.refresh_from_db()
        self.assertEqual(fresh, other.token)
        self.assertEqual(["Public"], other.esi_scope_groups)
        self.assertEqual("Public", other.esi_token_level)
        self.assertFalse(other.esi_suspended)

    def test_changing_replaces_the_linked_character(self):
        self.flag()
        self.callback(self.login(2, "Kell Varo"))
        self.callback(self.login(3, "Second Other"))
        self.assertEqual(3, self.linked().character_id)

    def test_only_public_scopes_are_asked_for(self):
        public = sorted(scopes_for(TokenType.PUBLIC))
        self.assertEqual(
            public,
            self.asked_scopes(
                dual_citizen=True,
                token_type=TokenType.BASIC,
                scope_groups="Market",
            ),
        )
        self.flag()
        self.callback(self.login(2, "Kell Varo"))
        self.assertEqual(
            public, self.asked_scopes(character_id="2", scope_groups="Market")
        )
        # Also once that login is dead: the page asks them to log in again.
        EveCharacter.objects.filter(character_id=2).update(
            esi_suspended=True, token=None
        )
        self.assertEqual(public, self.asked_scopes(character_id="2"))
        # Anyone else's public login still widens to Basic.
        EveCharacter.objects.filter(pk=self.main.pk).update(
            esi_token_level="Public"
        )
        self.assertNotEqual(public, self.asked_scopes(character_id="1"))

    def test_adding_it_again_the_usual_way_stays_public(self):
        self.flag()
        first = self.login(2, "Kell Varo")
        self.callback(first)
        wide = self.login(2, "Kell Varo", TokenType.BASIC)
        url = self.callback(wide, TokenType.BASIC, dual_citizen=False)
        self.assertIn("dual_citizen=public", url)
        character = self.linked()
        self.assertEqual(
            (first, "Public"),
            (
                character.token,
                character.esi_token_level,
            ),
        )
        self.assertTrue(stays_public(character))

    def test_a_new_owner_can_add_it_in_full(self):
        """Staying public is the flagged pilot's, not the character's."""
        other = self.make_other()
        EveCharacter.objects.filter(pk=other.pk).update(
            esi_token_level="Public"
        )
        buyer = self.make_user("buyer", 1004)
        self.flag()
        owner = self.user  # pylint: disable=access-member-before-definition
        link_character(owner, other)
        self.user = buyer
        self.callback(
            self.login(2, "Kell Varo", TokenType.BASIC),
            TokenType.BASIC,
            dual_citizen=False,
        )
        other.refresh_from_db()
        self.assertEqual((buyer, "Basic"), (other.user, other.esi_token_level))

    def test_an_applicants_main_is_not_the_answer(self):
        """Nobody of theirs is with us yet: it tells us nothing new."""
        EveCharacter.objects.filter(pk=self.main.pk).update(
            corporation_id=OTHER_CORP, alliance_id=OTHER_ALLIANCE
        )
        self.flag()
        url = self.callback(self.login(1, "Member Pilot"))
        self.assertIn("error=dual_citizen_main", url)
        self.assertIsNone(self.linked())

    def test_a_main_elsewhere_keeps_its_full_login(self):
        """Their main flies in the other group and an alt with us."""
        dead = self.login(1, "Member Pilot", TokenType.BASIC)
        EveCharacter.objects.filter(pk=self.main.pk).update(
            corporation_id=OTHER_CORP,
            alliance_id=OTHER_ALLIANCE,
            token=dead,
            esi_token_level="Basic",
            esi_scope_groups=["Basic"],
            esi_suspended=True,
        )
        self.make_pilot(self.user, 3, "Alt Pilot", OUR_CORP)
        self.flag()
        self.assertIn("linked", self.callback(self.login(1, "Member Pilot")))
        self.main.refresh_from_db()
        self.assertEqual("Basic", self.main.esi_token_level)
        full = self.login(1, "Member Pilot", TokenType.BASIC)
        self.callback(full, TokenType.BASIC, dual_citizen=False)
        self.main.refresh_from_db()
        self.assertEqual(full, self.main.token)
        self.assertFalse(self.main.esi_suspended)

    def test_a_dead_public_login_takes_the_next_one(self):
        other = self.make_other()
        EveCharacter.objects.filter(pk=other.pk).update(
            esi_token_level="Public", esi_suspended=True
        )
        self.flag()
        link_character(self.user, other)
        fresh = self.login(2, "Kell Varo", TokenType.BASIC)
        self.callback(fresh, TokenType.BASIC, dual_citizen=False)
        other.refresh_from_db()
        self.assertEqual(fresh, other.token)
        self.assertFalse(other.esi_suspended)
