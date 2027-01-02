from unittest.mock import patch

import factory

from django.conf import settings
from django.db import connection
from django.db.models import signals
from django.http import HttpRequest
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.contrib.auth.models import User

from esi.models import Token, Scope, CallbackRedirect
from app.links import site_url
from app.test import TestCase
from audit.models import AuditEntry
from discord.models import DiscordUser
from eveonline.models import (
    EveAlliance,
    EveCorporation,
    EveCharacter,
    EveCharacterLog,
    EveCharacterSkill,
    EveCharacterSkillset,
    EveSkillset,
    EveTag,
    EveCharacterTag,
    EvePlayer,
)
from eveonline.scopes import TokenType, token_type_str, add_scopes
from eveonline.helpers.characters import (
    orphan_character,
    user_primary_character,
    user_characters,
    set_primary_character,
)
from eveonline.endpoints.characters._helpers import (
    ESI_ADD_READY_SESSION_KEY,
    handle_add_character_esi_callback,
    discord_account_mismatch_redirect,
    reset_api_session_if_unbound_for_esi_add,
)

BASE_URL = "/api/eveonline/characters/"


def disconnect_character_signals():
    signals.post_save.disconnect(
        sender=EveCharacter,
        dispatch_uid="populate_eve_character_public_data",
    )
    signals.post_save.disconnect(
        sender=EveCharacter,
        dispatch_uid="populate_eve_character_private_data",
    )


class CharacterRouterTestCase(TestCase):
    """Test cases for the character router."""

    def setUp(self):
        disconnect_character_signals()

        # create test client
        self.client = Client()

        super().setUp()

    def make_superuser(self):
        self.user.is_superuser = True
        self.user.save()

    def make_character(
        self,
        user: User,
        character_id: int,
        name: str,
        is_primary: bool = False,
    ) -> EveCharacter:
        """Creates an EveCharacter with an ESI token."""
        token = Token.objects.create(
            user=user,
            character_id=character_id,
        )
        character = EveCharacter.objects.create(
            character_id=token.character_id,
            character_name=name,
            user=user,
            token=token,
        )
        if is_primary:
            set_primary_character(user=user, character=character)
        return character

    def test_get_characters_success(self):
        response = self.client.get(
            BASE_URL, HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_get_characters_failure_unauthorized(self):
        response = self.client.get(BASE_URL)
        self.assertEqual(response.status_code, 401)

    def test_get_character_by_id_failure_not_found(self):
        response = self.client.get(
            f"{BASE_URL}123", HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(response.status_code, 404)

    def test_get_character_by_id_failure_unauthorized(self):
        character = EveCharacter.objects.create(character_id=123)
        response = self.client.get(f"{BASE_URL}{character.character_id}")
        self.assertEqual(response.status_code, 401)

    def test_get_character_by_id(self):
        self.make_superuser()
        character = EveCharacter.objects.create(character_id=123)
        response = self.client.get(
            f"{BASE_URL}{character.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

    def test_get_primary_character_none(self):
        self.make_superuser()
        character = EveCharacter.objects.create(character_id=123)
        response = self.client.get(
            f"{BASE_URL}primary?character_id={character.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 404)

    def test_get_primary_character_endpoint_names_its_alliance(self):
        char = self.make_character(self.user, 123456, "Test Char", True)
        url = f"{BASE_URL}primary"
        auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        body = self.client.get(url, **auth).json()
        self.assertEqual(body["character_name"], "Test Char")
        self.assertIsNone(body["alliance_id"])
        self.assertIsNone(body["alliance_name"])

        EveAlliance.objects.create(alliance_id=99000001, name="Other Alliance")
        char.alliance_id = 99000001
        char.save()
        body = self.client.get(url, **auth).json()
        self.assertEqual(body["alliance_id"], 99000001)
        self.assertEqual(body["alliance_name"], "Other Alliance")

    def test_token_type_str(self):
        self.assertEqual("", token_type_str(None))
        self.assertEqual("", token_type_str(""))
        self.assertEqual("Basic", token_type_str("Basic"))
        self.assertEqual("Basic", token_type_str(TokenType.BASIC))
        self.assertEqual("Director", token_type_str(TokenType.DIRECTOR))
        self.assertEqual("DIRECTOR", token_type_str("TokenType.DIRECTOR"))

    def test_get_primary_character(self):
        primary = user_primary_character(self.user)
        self.assertIsNone(primary)

        self.make_character(self.user, 123456, "Test Char", True)

        primary = user_primary_character(self.user)
        self.assertEqual("Test Char", primary.character_name)

    def test_get_user_characters(self):
        chars = user_characters(self.user)
        self.assertEqual(0, len(chars))

        self.make_character(self.user, 123456, "Test Char 1")

        chars = user_characters(self.user)
        self.assertEqual(1, len(chars))

        self.make_character(self.user, 234567, "Test Char 2")

        chars = user_characters(self.user)
        self.assertEqual(2, len(chars))

    def test_get_character(self):
        self.make_superuser()

        char = self.make_character(self.user, 123456, "Test Char", True)
        response = self.client.get(
            f"{BASE_URL}{char.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

    def test_change_primary_character(self):
        # self.make_superuser()

        char1 = self.make_character(self.user, 123456, "Test Char 1", False)

        response = self.client.put(
            f"{BASE_URL}primary?character_id={char1.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            "Test Char 1", user_primary_character(self.user).character_name
        )

        char2 = self.make_character(self.user, 123457, "Test Char 2")

        response = self.client.put(
            f"{BASE_URL}primary?character_id={char2.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            "Test Char 2", user_primary_character(self.user).character_name
        )

    def test_primary_takes_nickname_from_another_player(self):
        char = self.make_character(self.user, 123458, "Taken Name")
        other_user = User.objects.create(username="other-pilot")
        other = EvePlayer.objects.create(
            user=other_user, nickname="Taken Name"
        )

        response = self.client.put(
            f"{BASE_URL}primary?character_id={char.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(char, user_primary_character(self.user))
        self.assertEqual(
            "Taken Name", EvePlayer.objects.get(user=self.user).nickname
        )
        other.refresh_from_db()
        self.assertEqual(f"player-{other.pk}", other.nickname)

    def test_primary_releases_stale_primary_on_another_player(self):
        char = self.make_character(self.user, 123459, "Moved Char")
        other_user = User.objects.create(username="old-owner")
        other = EvePlayer.objects.create(
            user=other_user, nickname="Moved Char", primary_character=char
        )

        response = self.client.put(
            f"{BASE_URL}primary?character_id={char.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        other.refresh_from_db()
        self.assertIsNone(other.primary_character)
        self.assertEqual(f"player-{other.pk}", other.nickname)
        self.assertEqual(
            char, EvePlayer.objects.get(user=self.user).primary_character
        )

    def make_token(self, char_id: int) -> Token:
        return Token.objects.create(
            user=self.user,
            character_id=char_id,
            character_name=f"TestChar {char_id}",
            character_owner_hash=f"new hash {char_id}",
        )

    def make_request(
        self, redirect_url: str = "/", add_char_id=None
    ) -> HttpRequest:
        req = HttpRequest()
        req.user = self.user
        req.session = self.client.session
        req.session["redirect_url"] = redirect_url
        if add_char_id:
            req.session["add_character_id"] = str(add_char_id)
        else:
            req.session.pop("add_character_id", None)
        return req

    def test_add_esi_character_new(self):
        char_id = 1234
        req = self.make_request()
        token = self.make_token(char_id)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.filter(character_id=char_id).first()
        self.assertEqual(f"TestChar {char_id}", new_char.character_name)
        self.assertEqual("Basic", new_char.esi_token_level)
        self.assertFalse(new_char.esi_suspended)
        self.assertEqual(char_id, new_char.token.character_id)
        self.assertEqual(
            f"new hash {char_id}", new_char.token.character_owner_hash
        )

    def test_add_esi_character_new_records_faction_warfare(self):
        char_id = 1235
        req = self.make_request()
        token = self.make_token(char_id)
        add_scopes(TokenType.BASIC, token)
        add_scopes(TokenType.FACTION_WARFARE, token)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.get(character_id=char_id)
        self.assertEqual("Basic", new_char.esi_token_level)
        self.assertEqual(
            ["Basic", "FactionWarfare"], new_char.esi_scope_groups
        )

    def test_add_esi_character_new_records_picked_groups(self):
        char_id = 1237
        req = self.make_request()
        req.session["add_scope_groups"] = ["Industry", "Market"]
        token = self.make_token(char_id)
        add_scopes(TokenType.BASIC, token)
        add_scopes(TokenType.FACTION_WARFARE, token)
        add_scopes(TokenType.INDUSTRY, token)
        add_scopes(TokenType.MARKET, token)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.get(character_id=char_id)
        self.assertEqual(
            ["Basic", "Industry", "Market", "FactionWarfare"],
            new_char.esi_scope_groups,
        )
        self.assertNotIn("add_scope_groups", req.session)

    def test_add_esi_character_new_without_faction_warfare_scopes(self):
        char_id = 1236
        req = self.make_request()
        token = self.make_token(char_id)
        add_scopes(TokenType.BASIC, token)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.get(character_id=char_id)
        self.assertEqual(["Basic"], new_char.esi_scope_groups)

    def test_add_esi_character_update(self):
        char_id = 2345
        self.make_character(self.user, char_id, "TestChar 2345")

        req = self.make_request("/", char_id)
        token = self.make_token(char_id)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.filter(character_id=char_id).first()
        self.assertEqual(f"TestChar {char_id}", new_char.character_name)
        self.assertEqual("Basic", new_char.esi_token_level)
        self.assertFalse(new_char.esi_suspended)
        self.assertEqual(char_id, new_char.token.character_id)
        self.assertEqual(
            f"new hash {char_id}", new_char.token.character_owner_hash
        )

        log = EveCharacterLog.objects.filter(
            username=self.user.username
        ).first()
        self.assertEqual(f"TestChar {char_id}", log.character_name)

    def test_add_esi_character_update_incorrect(self):
        char_id = 7890
        req = self.make_request("/testing", 1000)
        token = self.make_token(char_id)

        response = handle_add_character_esi_callback(
            req, token, TokenType.BASIC
        )

        self.assertIn("/testing?error=wrong_character", response.url)

    def test_wrong_character_keeps_the_campaign_return_query(self):
        req = self.make_request(
            "https://my.minmatar.org/campaigns/aldodan-yc128/?include=3001#you",
            1000,
        )
        token = self.make_token(7891)

        response = handle_add_character_esi_callback(
            req, token, TokenType.BASIC
        )

        self.assertIn("include=3001", response.url)
        self.assertIn("error=wrong_character", response.url)
        self.assertIn("#you", response.url)
        self.assertLess(response.url.index("?"), response.url.index("#"))

    def test_add_esi_character_update_no_token(self):
        char_id = 3456
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")
        char.token.delete()
        char.token = None
        char.save()

        req = self.make_request()
        token = self.make_token(char_id)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.filter(character_id=char_id).first()
        self.assertEqual(f"TestChar {char_id}", new_char.character_name)
        self.assertEqual("Basic", new_char.esi_token_level)
        self.assertFalse(new_char.esi_suspended)
        self.assertEqual(char_id, new_char.token.character_id)
        self.assertEqual(
            f"new hash {char_id}", new_char.token.character_owner_hash
        )

    def test_add_esi_character_relinks_orphaned_unlinked_character(self):
        char_id = 365375372
        EveCharacter.objects.create(
            character_id=char_id,
            character_name="Orphan Char",
            user=None,
            token=None,
            esi_token_level="TokenType.BASIC",
            esi_scope_groups=["TokenType.BASIC"],
        )
        req = self.make_request()
        token = self.make_token(char_id)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.get(character_id=char_id)
        self.assertEqual(self.user, new_char.user)
        self.assertEqual(token, new_char.token)
        self.assertEqual(new_char, user_primary_character(self.user))

    def test_reset_api_session_logs_out_leftover_session(self):
        req = self.make_request()
        req.user = self.user
        reset_api_session_if_unbound_for_esi_add(req)
        self.assertFalse(req.user.is_authenticated)
        self.assertTrue(req.session.get(ESI_ADD_READY_SESSION_KEY))

    def test_reset_api_session_keeps_bound_session(self):
        req = self.make_request()
        req.user = self.user
        req.session[ESI_ADD_READY_SESSION_KEY] = True
        reset_api_session_if_unbound_for_esi_add(req)
        self.assertEqual(self.user, req.user)
        self.assertTrue(req.session.get(ESI_ADD_READY_SESSION_KEY))

    def test_reset_api_session_skips_logout_during_esi_callback(self):
        req = self.make_request()
        req.user = self.user
        req.session.save()
        CallbackRedirect.objects.create(
            session_key=req.session.session_key,
            url="/",
            state="sso-state",
        )
        reset_api_session_if_unbound_for_esi_add(req)
        self.assertEqual(self.user, req.user)
        self.assertFalse(req.session.get(ESI_ADD_READY_SESSION_KEY))

    def test_discord_account_mismatch_redirects_when_session_user_differs(
        self,
    ):
        other = User.objects.create_user(username="other-discord-session")
        req = self.make_request("/account")
        req.user = other
        response = discord_account_mismatch_redirect(
            req, "/account", self.user.id
        )
        self.assertIsNotNone(response)
        self.assertIn("error=wrong_discord_account", response.url)

    def test_link_without_an_account_is_refused(self):
        req = self.make_request("/account")
        req.user = self.user
        response = discord_account_mismatch_redirect(req, "/account")
        self.assertIn("error=missing_account", response.url)

    def test_add_character_endpoint_refuses_a_link_without_an_account(self):
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        response = self.client.get(
            f"{BASE_URL}add", {"redirect_url": "/account"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("error=missing_account", response.url)
        self.assertNotIn("login.eveonline.com", response.url)

    def test_discord_account_mismatch_allows_matching_user(self):
        req = self.make_request("/account")
        req.user = self.user
        self.assertIsNone(
            discord_account_mismatch_redirect(req, "/account", self.user.id)
        )

    def test_add_character_endpoint_rejects_mismatched_account_user_id(self):
        jwt_user = User.objects.create_user(username="jwt-account-user")
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        response = self.client.get(
            f"{BASE_URL}add",
            {
                "redirect_url": "/account",
                "account_user_id": jwt_user.id,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("error=wrong_discord_account", response.url)

    def sign_in_to_api_as_wrong_account(self) -> dict:
        """Hold a ready API session as self.user; returns the params of an
        add-character link for a different site account."""
        account = User.objects.create_user(username="jwt-account-user")
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        return {"redirect_url": "/account", "account_user_id": account.id}

    def test_second_try_after_a_mismatch_asks_discord_again(self):
        params = self.sign_in_to_api_as_wrong_account()
        refused = self.client.get(f"{BASE_URL}add", params)
        self.assertIn("error=wrong_discord_account", refused.url)

        retry = self.client.get(f"{BASE_URL}add", params)

        self.assertEqual(retry.status_code, 302)
        self.assertIn("/oauth2/login/", retry.url)
        self.assertNotIn("wrong_discord_account", retry.url)

    def test_right_account_reaches_eve_login_after_a_mismatch(self):
        params = self.sign_in_to_api_as_wrong_account()
        self.client.get(f"{BASE_URL}add", params)
        self.client.get(f"{BASE_URL}add", params)
        self.client.force_login(User.objects.get(id=params["account_user_id"]))

        response = self.client.get(f"{BASE_URL}add", params)

        self.assertEqual(response.status_code, 302)
        self.assertIn("login.eveonline.com", response.url)

    def test_wrong_account_again_is_refused_and_attaches_nothing(self):
        params = self.sign_in_to_api_as_wrong_account()
        self.client.get(f"{BASE_URL}add", params)
        self.client.get(f"{BASE_URL}add", params)
        self.client.force_login(self.user)

        with patch(
            "eveonline.endpoints.characters.add_character"
            ".handle_add_character_esi_callback"
        ) as attach:
            response = self.client.get(f"{BASE_URL}add", params)

        self.assertIn("error=wrong_discord_account", response.url)
        attach.assert_not_called()
        self.assertFalse(EveCharacter.objects.exists())
        self.assertFalse(Token.objects.exists())

    def test_mismatch_keeps_the_session_while_an_eve_login_is_in_progress(
        self,
    ):
        params = self.sign_in_to_api_as_wrong_account()
        CallbackRedirect.objects.create(
            session_key=self.client.session.session_key,
            url="/",
            state="sso-state",
        )

        response = self.client.get(f"{BASE_URL}add", params)

        self.assertIn("error=wrong_discord_account", response.url)
        self.assertEqual(
            str(self.user.id), self.client.session["_auth_user_id"]
        )

    def test_add_character_refuses_off_site_redirect(self):
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        response = self.client.get(
            f"{BASE_URL}add",
            {"redirect_url": "https://evil.example/phish"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            site_url("/account/"), self.client.session["redirect_url"]
        )

    def test_add_character_keeps_site_redirect(self):
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        target = site_url("/friend")
        self.client.get(f"{BASE_URL}add", {"redirect_url": target})
        self.assertEqual(target, self.client.session["redirect_url"])

    def test_add_character_keeps_chained_add_step_on_this_host(self):
        """Campaign "Update all" sends each login on to the next one."""
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        next_step = (
            "http://testserver/api/eveonline/characters/add"
            f"?character_id=2&redirect_url={site_url('/campaigns/')}"
        )
        self.client.get(f"{BASE_URL}add", {"redirect_url": next_step})
        self.assertEqual(next_step, self.client.session["redirect_url"])

    def test_add_character_refuses_add_step_on_another_host(self):
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        self.client.get(
            f"{BASE_URL}add",
            {
                "redirect_url": "https://evil.example/api/eveonline/characters/add"
            },
        )
        self.assertEqual(
            site_url("/account/"), self.client.session["redirect_url"]
        )

    def test_add_character_endpoint_remembers_picked_groups(self):
        self.client.force_login(self.user)
        session = self.client.session
        session[ESI_ADD_READY_SESSION_KEY] = True
        session.save()
        response = self.client.get(
            f"{BASE_URL}add",
            {
                "redirect_url": "/account",
                "account_user_id": self.user.id,
                "token_type": "Basic",
                "scope_groups": "Industry,Market,Executor",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            ["Industry", "Market"], self.client.session["add_scope_groups"]
        )

    def test_add_character_logs_out_leftover_session_then_requires_discord(
        self,
    ):
        jwt_user = User.objects.create_user(username="jwt-account-user")
        self.client.force_login(self.user)
        response = self.client.get(
            f"{BASE_URL}add",
            {
                "redirect_url": "/account",
                "account_user_id": jwt_user.id,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/oauth2/login/", response.url)
        self.assertNotIn("wrong_discord_account", response.url)
        self.assertTrue(self.client.session.get(ESI_ADD_READY_SESSION_KEY))

    def test_add_esi_character_uses_request_user_not_token_user(self):
        other = User.objects.create_user(username="other-session-user")
        char_id = 888001
        token = Token.objects.create(
            user=other,
            character_id=char_id,
            character_name="Session Mixup",
            character_owner_hash="mix-hash",
        )
        req = self.make_request()
        handle_add_character_esi_callback(req, token, TokenType.BASIC)
        new_char = EveCharacter.objects.get(character_id=char_id)
        self.assertEqual(self.user, new_char.user)
        self.assertEqual(new_char, user_primary_character(self.user))

    def test_add_esi_character_update_less_scopes(self):
        char_id = 4567
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")

        scope = Scope.objects.create(name="TestScope.1")

        self.assertEqual(0, len(char.token.scopes.all()))
        char.token.scopes.add(scope)
        char.token.character_owner_hash = "Old hash"
        char.token.save()
        self.assertEqual(1, len(char.token.scopes.all()))

        req = self.make_request()
        token = self.make_token(char_id)

        handle_add_character_esi_callback(req, token, TokenType.BASIC)

        new_char = EveCharacter.objects.filter(character_id=char_id).first()
        self.assertEqual(f"TestChar {char_id}", new_char.character_name)
        self.assertFalse(new_char.esi_suspended)
        self.assertEqual(char_id, new_char.token.character_id)
        self.assertEqual("Old hash", new_char.token.character_owner_hash)

    def test_readd_from_another_account_moves_despite_fewer_scopes(self):
        char_id = 4568
        old_owner = User.objects.create_user(username="old-discord-account")
        char = self.make_character(old_owner, char_id, f"TestChar {char_id}")
        add_scopes(TokenType.DIRECTOR, char.token)
        char.esi_scope_groups = [token_type_str(TokenType.DIRECTOR)]
        char.save()
        old_token_id = char.token_id

        token = self.make_token(char_id)
        add_scopes(TokenType.BASIC, token)
        self.assertLess(
            token.scopes.count(),
            Token.objects.get(pk=old_token_id).scopes.count(),
        )

        handle_add_character_esi_callback(
            self.make_request(), token, TokenType.BASIC
        )

        moved = EveCharacter.objects.get(character_id=char_id)
        self.assertEqual(self.user, moved.user)
        self.assertEqual(token.pk, moved.token_id)
        self.assertFalse(Token.objects.filter(pk=old_token_id).exists())
        self.assertEqual(moved, user_primary_character(self.user))
        # The old account's Director grant doesn't follow the character.
        self.assertNotIn(
            token_type_str(TokenType.DIRECTOR), moved.esi_scope_groups or []
        )

    def move_character(self, old_owner, char_id=4569):
        """Add a character that belongs to old_owner as self.user; returns
        it, its audit entries and the queued channel messages."""
        self.make_character(old_owner, char_id, "Moving Char")
        with patch(
            "eveonline.helpers.characters.ownership.queue_channel_message"
        ) as post:
            handle_add_character_esi_callback(
                self.make_request(), self.make_token(char_id), TokenType.BASIC
            )
        return (
            EveCharacter.objects.get(character_id=char_id),
            list(AuditEntry.objects.filter(category="character_moved")),
            post.call_args_list,
        )

    def test_a_move_between_accounts_is_logged_and_posted(self):
        old_owner = User.objects.create_user(username="old-discord-account")

        moved, entries, posts = self.move_character(old_owner)

        self.assertEqual(self.user, moved.user)
        self.assertEqual(1, len(entries))
        self.assertEqual(
            (self.user, moved), (entries[0].user, entries[0].character)
        )
        for part in ("Moving Char", old_owner.username, self.user.username):
            self.assertIn(part, entries[0].summary)
        self.assertEqual(1, len(posts))
        self.assertEqual(
            settings.DISCORD_PEOPLE_TEAM_CHANNEL_ID, posts[0].args[0]
        )
        message = posts[0].kwargs["message"]
        self.assertIn(f"(account {old_owner.pk})", message)
        self.assertIn(f"/audit/auditentry/{entries[0].pk}/change/", message)

    def test_a_moved_main_stops_being_the_old_accounts_main(self):
        """Even when the new account already has a main of its own."""
        self.make_character(self.user, 4570, "New Main", is_primary=True)
        old_owner = User.objects.create_user(username="old-discord-account")
        char = self.make_character(
            old_owner, 4569, "Moving Char", is_primary=True
        )

        handle_add_character_esi_callback(
            self.make_request(), self.make_token(4569), TokenType.BASIC
        )

        char.refresh_from_db()
        self.assertEqual(self.user, char.user)
        self.assertIsNone(user_primary_character(old_owner))
        self.assertEqual(4570, user_primary_character(self.user).character_id)

    def test_refreshing_your_own_character_is_not_a_move(self):
        _, entries, posts = self.move_character(self.user)
        self.assertEqual(([], []), (entries, posts))

    def test_claiming_a_removed_character_is_logged_but_not_posted(self):
        old_owner = User.objects.create_user(username="old-discord-account")
        char = self.make_character(old_owner, 4571, "Removed Char")
        orphan_character(char)
        with patch(
            "eveonline.helpers.characters.ownership.queue_channel_message"
        ) as post:
            handle_add_character_esi_callback(
                self.make_request(), self.make_token(4571), TokenType.BASIC
            )
        entry = AuditEntry.objects.get(category="character_moved")
        self.assertIn("from no account", entry.summary)
        post.assert_not_called()

    def test_a_character_linked_only_by_its_token_names_that_account(self):
        old_owner = User.objects.create_user(username="old-discord-account")
        char = self.make_character(old_owner, 4572, "Legacy Char")
        EveCharacter.objects.filter(pk=char.pk).update(user=None)
        with patch(
            "eveonline.helpers.characters.ownership.queue_channel_message"
        ) as post:
            handle_add_character_esi_callback(
                self.make_request(), self.make_token(4572), TokenType.BASIC
            )
        self.assertIn(
            old_owner.username,
            AuditEntry.objects.get(category="character_moved").summary,
        )
        post.assert_called_once()

    def test_add_industry_token_replaces_director_with_upgraded_token(self):
        char_id = 99001
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")
        add_scopes(TokenType.DIRECTOR, char.token)
        char.esi_token_level = "Director"
        char.esi_scope_groups = ["Basic"]
        char.save()
        director_token_id = char.token_id

        upgraded_token = self.make_token(char_id)
        add_scopes(TokenType.DIRECTOR, upgraded_token)
        add_scopes(TokenType.INDUSTRY, upgraded_token)

        req = self.make_request("/", char_id)
        handle_add_character_esi_callback(
            req, upgraded_token, TokenType.INDUSTRY
        )

        new_char = EveCharacter.objects.filter(character_id=char_id).first()
        self.assertEqual(upgraded_token.pk, new_char.token_id)
        self.assertIn("Industry", new_char.esi_scope_groups)
        self.assertFalse(Token.objects.filter(pk=director_token_id).exists())
        self.assertEqual(1, Token.objects.filter(character_id=char_id).count())

    def test_re_adding_a_token_queues_a_full_sync(self):
        char_id = 99005
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")
        new_token = self.make_token(char_id)
        add_scopes(TokenType.BASIC, new_token)

        req = self.make_request("/", char_id)
        with patch(
            "eveonline.endpoints.characters._helpers.live_esi_allowed",
            return_value=True,
        ), patch(
            "eveonline.endpoints.characters._helpers.character_sync.queue_full_sync"
        ) as queue:
            handle_add_character_esi_callback(req, new_token, TokenType.BASIC)

        queue.assert_called_once()
        self.assertEqual(char.pk, queue.call_args.args[0].pk)

    def test_a_discarded_narrower_token_queues_nothing(self):
        char_id = 99006
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")
        add_scopes(TokenType.DIRECTOR, char.token)
        narrower = self.make_token(char_id)

        req = self.make_request("/", char_id)
        with patch(
            "eveonline.endpoints.characters._helpers.live_esi_allowed",
            return_value=True,
        ), patch(
            "eveonline.endpoints.characters._helpers.character_sync.queue_full_sync"
        ) as queue:
            handle_add_character_esi_callback(req, narrower, TokenType.BASIC)

        queue.assert_not_called()

    def test_add_industry_token_rejects_downgrade(self):
        char_id = 99003
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")
        add_scopes(TokenType.DIRECTOR, char.token)
        char.esi_token_level = "Director"
        char.save()
        director_token_id = char.token_id

        industry_only_token = self.make_token(char_id)
        add_scopes(TokenType.INDUSTRY, industry_only_token)

        req = self.make_request("/", char_id)
        handle_add_character_esi_callback(
            req, industry_only_token, TokenType.INDUSTRY
        )

        new_char = EveCharacter.objects.filter(character_id=char_id).first()
        self.assertEqual(director_token_id, new_char.token_id)
        self.assertNotIn("Industry", new_char.esi_scope_groups)
        self.assertFalse(
            Token.objects.filter(pk=industry_only_token.pk).exists()
        )

    def test_add_industry_token_merges_scope_groups_on_same_token(self):
        char_id = 99002
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")
        add_scopes(TokenType.BASIC, char.token)
        char.esi_scope_groups = ["Basic"]
        char.save()

        req = self.make_request("/", char_id)
        add_scopes(TokenType.INDUSTRY, char.token)
        handle_add_character_esi_callback(req, char.token, TokenType.INDUSTRY)

        new_char = EveCharacter.objects.filter(character_id=char_id).first()
        self.assertIn("Industry", new_char.esi_scope_groups)
        self.assertIn("Basic", new_char.esi_scope_groups)

    def test_get_skillsets(self):
        char_id = 5678
        char = self.make_character(self.user, char_id, f"TestChar {char_id}")

        skillset = EveSkillset.objects.create(
            name="Test skillset",
            skills="",
            total_skill_points=1234567,
        )
        EveCharacterSkillset.objects.create(
            eve_skillset=skillset,
            character=char,
            progress=0.6,
            missing_skills="[]",
        )

        response = self.client.get(
            f"{BASE_URL}{char_id}/skillsets",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        skillsets = response.json()
        self.assertEqual(1, len(skillsets))
        self.assertEqual("Test skillset", skillsets[0]["name"])
        self.assertAlmostEqual(0.6, skillsets[0]["progress"])

    def test_get_character_with_token_issue(self):
        char = self.make_character(
            self.user, 123456, "Test Char suspended", False
        )
        char.esi_suspended = True
        char.esi_token_level = "Super"
        char.save()

        DiscordUser.objects.create(
            user=self.user,
            id=1234,
            discord_tag="tag",
        )
        set_primary_character(self.user, char)

        response = self.client.get(
            f"{BASE_URL}summary",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

        data = response.json()

        chars = data["characters"]

        self.assertEqual(1, len(chars))
        self.assertEqual("SUSPENDED", chars[0]["token_status"])

    def test_character_summary_without_primary(self):
        char = self.make_character(self.user, 123456, "Test Char suspended")
        char.esi_token_level = "Super"
        char.save()

        DiscordUser.objects.create(
            user=self.user,
            id=1234,
            discord_tag="tag",
        )
        response = self.client.get(
            f"{BASE_URL}summary",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(1, len(data["characters"]))
        for char in data["characters"]:
            self.assertFalse(char["is_primary"])

    def tag_request(self, method, char, path="", data=None):
        return getattr(self.client, method)(
            f"{BASE_URL}{char.character_id}/tags{path}",
            data=data,
            content_type="text/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def get_roles(self):
        response = self.client.get(
            f"{BASE_URL}roles", HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_removing_a_tag_uses_the_tag_id(self):
        char = self.make_character(self.user, 123456, "Test Char")
        EveTag.objects.create(title="Unused", description="unused")
        tag = EveTag.objects.create(title="FAX", description="fax")
        link = EveCharacterTag.objects.create(character=char, tag=tag)
        self.assertNotEqual(link.id, tag.id)

        for _ in range(2):  # a repeated click is harmless
            response = self.tag_request("delete", char, f"/{tag.id}")
            self.assertEqual(response.status_code, 200)
        self.assertFalse(EveCharacterTag.objects.exists())

    def test_tags_of_an_unknown_character_or_tag_are_not_found(self):
        ghost = EveCharacter(character_id=404404)
        for method, path, data in (
            ("post", "", [1]),
            ("put", "", [1]),
            ("delete", "/1", None),
        ):
            response = self.tag_request(method, ghost, path, data)
            self.assertEqual(response.status_code, 404, method)

        char = self.make_character(self.user, 123456, "Test Char")
        tag = EveTag.objects.create(title="FAX", description="fax")
        for method in ("post", "put"):
            response = self.tag_request(
                method, char, data=[tag.id, tag.id + 1000]
            )
            self.assertEqual(response.status_code, 404, method)
        self.assertFalse(EveCharacterTag.objects.exists())

    def test_roles_lists_own_characters_main_first(self):
        alt = self.make_character(self.user, 1001, "Alt")
        main = self.make_character(self.user, 1002, "Main")
        other = User.objects.create(username="someone-else")
        self.make_character(other, 1003, "Not mine")
        set_primary_character(self.user, main)
        tag = EveTag.objects.create(title="FAX", description="fax")
        EveCharacterTag.objects.create(character=alt, tag=tag)
        EveCharacter.objects.filter(pk=alt.pk).update(roles_set_by="skills")

        self.assertEqual(
            self.get_roles(),
            [
                {
                    "character_id": 1002,
                    "character_name": "Main",
                    "is_primary": True,
                    "role_ids": [],
                    "filled_from_skills": False,
                },
                {
                    "character_id": 1001,
                    "character_name": "Alt",
                    "is_primary": False,
                    "role_ids": [tag.id],
                    "filled_from_skills": True,
                },
            ],
        )

        self.assertEqual(
            self.tag_request("post", alt, data=[tag.id]).status_code, 200
        )
        self.assertFalse(self.get_roles()[1]["filled_from_skills"])

    def test_roles_without_characters_or_sign_in(self):
        self.assertEqual(self.get_roles(), [])
        self.assertEqual(self.client.get(f"{BASE_URL}roles").status_code, 401)

    def test_roles_reads_tags_in_one_query(self):
        for number in range(5):
            self.make_character(self.user, 2000 + number, f"Alt {number}")
        with CaptureQueriesContext(connection) as queries:
            self.get_roles()
        tag_reads = [
            q for q in queries if "evecharactertag" in q["sql"].lower()
        ]
        self.assertEqual(len(tag_reads), 1)

    def test_manage_character_tags(self):
        char = self.make_character(self.user, 123456, "Test Char")
        tag1 = EveTag.objects.create(title="Test 1", description="Desc 1")
        tag2 = EveTag.objects.create(title="Test 2", description="Desc 2")
        EveTag.objects.create(title="Test 3", description="Desc 3")

        response = self.client.get(
            f"{BASE_URL}tags",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [
                {
                    "id": 1,
                    "title": "Test 1",
                    "description": "Desc 1",
                    "image_name": None,
                },
                {
                    "id": 2,
                    "title": "Test 2",
                    "description": "Desc 2",
                    "image_name": None,
                },
                {
                    "id": 3,
                    "title": "Test 3",
                    "description": "Desc 3",
                    "image_name": None,
                },
            ],
        )

        EveCharacterTag.objects.create(character=char, tag=tag1)
        EveCharacterTag.objects.create(character=char, tag=tag2)

        response = self.client.get(
            f"{BASE_URL}{char.character_id}/tags",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [
                {
                    "id": 1,
                    "title": "Test 1",
                    "description": "Desc 1",
                    "image_name": None,
                },
                {
                    "id": 2,
                    "title": "Test 2",
                    "description": "Desc 2",
                    "image_name": None,
                },
            ],
            response.json(),
        )

        response = self.client.post(
            f"{BASE_URL}{char.character_id}/tags",
            data=[3],
            content_type="text/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            f"{BASE_URL}{char.character_id}/tags",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [
                {
                    "id": 1,
                    "title": "Test 1",
                    "description": "Desc 1",
                    "image_name": None,
                },
                {
                    "id": 2,
                    "title": "Test 2",
                    "description": "Desc 2",
                    "image_name": None,
                },
                {
                    "id": 3,
                    "title": "Test 3",
                    "description": "Desc 3",
                    "image_name": None,
                },
            ],
            response.json(),
        )

        response = self.client.delete(
            f"{BASE_URL}{char.character_id}/tags/2",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            f"{BASE_URL}{char.character_id}/tags",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [
                {
                    "id": 1,
                    "title": "Test 1",
                    "description": "Desc 1",
                    "image_name": None,
                },
                {
                    "id": 3,
                    "title": "Test 3",
                    "description": "Desc 3",
                    "image_name": None,
                },
            ],
            response.json(),
        )

        response = self.client.put(
            f"{BASE_URL}{char.character_id}/tags",
            data=[2, 3],
            content_type="text/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            f"{BASE_URL}{char.character_id}/tags",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [
                {
                    "id": 2,
                    "title": "Test 2",
                    "description": "Desc 2",
                    "image_name": None,
                },
                {
                    "id": 3,
                    "title": "Test 3",
                    "description": "Desc 3",
                    "image_name": None,
                },
            ],
            response.json(),
        )

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def _queries_for(self, path):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(
                f"{BASE_URL}{path}",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(response.status_code, 200)
        return response.json(), len(queries)

    def test_summary_queries_do_not_grow_with_characters(self):
        DiscordUser.objects.create(user=self.user, id=1234, discord_tag="tag")
        corporation = EveCorporation.objects.create(
            corporation_id=98000001, name="Test Corporation"
        )
        alliance = EveAlliance.objects.create(
            alliance_id=99000001, name="Test Alliance"
        )

        def add(character_id):
            char = self.make_character(
                self.user, character_id, f"Pilot {character_id}", False
            )
            char.corporation_id = corporation.corporation_id
            char.alliance_id = alliance.alliance_id
            char.esi_token_level = "Basic"
            char.save()

        add(20001)
        _, one = self._queries_for("summary")
        # In a corporation and an alliance the site doesn't know.
        add(20002)
        EveCharacter.objects.filter(character_id=20002).update(
            corporation_id=98000002, alliance_id=99000002
        )
        add(20003)
        data, three = self._queries_for("summary")

        self.assertEqual(one, three)
        self.assertEqual(
            {
                c["character_id"]: (
                    c["corp_name"],
                    c["alliance_name"],
                    c["token_status"],
                )
                for c in data["characters"]
            },
            {
                20001: ("Test Corporation", "Test Alliance", "ACTIVE"),
                20002: ("", "", "ACTIVE"),
                20003: ("Test Corporation", "Test Alliance", "ACTIVE"),
            },
        )

    def test_token_queries_do_not_grow_with_tokens(self):
        char = self.make_character(self.user, 10002, "Test Pilot", False)
        path = f"{char.character_id}/tokens"
        first, one = self._queries_for(path)
        extra = Token.objects.create(
            character_id=char.character_id, user=self.user
        )
        extra.scopes.add(Scope.objects.create(name="esi-test.scope.v1"))
        # Someone else's token for the character is never listed.
        Token.objects.create(
            character_id=char.character_id,
            user=User.objects.create(username="previous owner"),
        )
        tokens, three = self._queries_for(path)

        self.assertEqual(one, three)
        self.assertEqual(
            [t["id"] for t in tokens], [first[0]["id"], str(extra.pk)]
        )
        self.assertEqual(tokens[1]["scopes"], ["esi-test.scope.v1"])

    def test_get_character_tokens(self):
        self.make_superuser()

        char = self.make_character(
            user=self.user,
            character_id=10001,
            name="Test Pilot",
            is_primary=True,
        )
        char.esi_token_level = "Basic"
        char.save()

        self.assertIsNotNone(char.token)

        response = self.client.get(
            f"{BASE_URL}{char.character_id}/tokens",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        tokens = response.json()
        self.assertEqual(1, len(tokens))
        self.assertEqual("ACTIVE", tokens[0]["token_state"])
        self.assertEqual("Basic", tokens[0]["requested_level"])
        self.assertEqual("Public", tokens[0]["actual_level"])
        self.assertEqual(["Public"], tokens[0]["actual_groups"])

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_delete_character_orphans_instead_of_hard_delete(self):
        char = self.make_character(
            user=self.user,
            character_id=10002,
            name="Orphan Pilot",
            is_primary=True,
        )
        EveCharacterSkill.objects.create(
            character=char,
            skill_id=1,
            skill_name="Test Skill",
            skill_points=1000,
            skill_level=1,
        )
        token_id = char.token_id

        response = self.client.delete(
            f"{BASE_URL}{char.character_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

        char.refresh_from_db()
        self.assertIsNone(char.user)
        self.assertIsNone(char.token)
        self.assertFalse(Token.objects.filter(pk=token_id).exists())
        self.assertTrue(
            EveCharacterSkill.objects.filter(character=char).exists()
        )
        self.assertFalse(
            EveCharacter.objects.filter(
                user=self.user, character_id=char.character_id
            ).exists()
        )
        self.assertIsNone(user_primary_character(self.user))
