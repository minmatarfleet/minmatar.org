from esi.models import Scope, Token

from app.test import TestCase
from eveonline.scopes import (
    BASIC_SCOPES,
    DIRECTOR_SCOPES,
    INDUSTRY_SCOPES,
    NOT_GATED_SCOPES,
    TokenType,
    scope_group,
    scope_groups,
    scopes_for,
    token_satisfies_type,
)


def token_with(scopes) -> Token:
    token = Token.objects.create(character_id=1)
    for name in scopes:
        token.scopes.add(Scope.objects.get_or_create(name=name)[0])
    return token


BASIC_BEFORE = set(BASIC_SCOPES) - NOT_GATED_SCOPES["Basic"]
DIRECTOR_BEFORE = set(DIRECTOR_SCOPES) - NOT_GATED_SCOPES["Director"]


class ScopesAddedLaterTestCase(TestCase):
    def test_tokens_granted_before_still_pass_gates(self):
        industry = token_with(BASIC_BEFORE | set(INDUSTRY_SCOPES))
        self.assertTrue(token_satisfies_type(industry, TokenType.BASIC))
        self.assertTrue(token_satisfies_type(industry, TokenType.INDUSTRY))
        self.assertEqual(["Industry"], scope_groups(industry))

        director = token_with(BASIC_BEFORE | DIRECTOR_BEFORE)
        self.assertTrue(token_satisfies_type(director, TokenType.DIRECTOR))

    def test_a_scope_another_group_lists_stays_gated(self):
        # Corporation contracts are new to Director but always were Market.
        contracts = "esi-contracts.read_corporation_contracts.v1"
        market = token_with(set(scopes_for(TokenType.MARKET)) - {contracts})
        self.assertFalse(token_satisfies_type(market, TokenType.MARKET))

    def test_a_full_director_token_reads_as_director(self):
        director = token_with(scopes_for(TokenType.DIRECTOR))
        self.assertEqual("Director", scope_group(director))
        self.assertNotIn("Market", scope_groups(director))

    def test_fleet_commander_asks_for_contacts(self):
        scopes = scopes_for(TokenType.FLEET_COMMANDER)
        self.assertIn("esi-characters.read_contacts.v1", scopes)
        self.assertIn("esi-characters.write_contacts.v1", scopes)
        self.assertIn("esi-fittings.write_fittings.v1", scopes)

    def test_a_fittings_only_fc_token_stays_fleet_commander(self):
        # Granted before contacts joined the group: still an FC token.
        fc = token_with(
            BASIC_BEFORE
            | {"esi-fittings.write_fittings.v1"}
            | set(DIRECTOR_SCOPES)
        )
        self.assertTrue(token_satisfies_type(fc, TokenType.FLEET_COMMANDER))
        self.assertIn("FleetCommander", scope_groups(fc))

    def test_basic_asks_for_the_december_scopes_but_not_mail(self):
        basic = scopes_for(TokenType.BASIC)
        for scope in (
            "esi-wallet.read_character_wallet.v1",
            "esi-access.read_lists.v1",
            "esi-activities.read_character.v1",
            "esi-structures.read_character.v1",
            "esi-contracts.read_character_contracts.v1",
            "esi-markets.read_character_orders.v1",
        ):
            self.assertIn(scope, basic)
        self.assertNotIn("esi-characters.read_loyalty.v1", basic)
        self.assertIn(
            "esi-characters.read_loyalty.v1",
            scopes_for(TokenType.FACTION_WARFARE),
        )
        self.assertNotIn("esi-mail.read_mail.v1", basic)
        # A Basic token from before the wallet scope still passes gates.
        self.assertTrue(
            token_satisfies_type(token_with(BASIC_BEFORE), TokenType.BASIC)
        )

    def test_a_basic_token_is_not_read_as_market(self):
        self.assertEqual(
            "Basic", scope_group(token_with(scopes_for(TokenType.BASIC)))
        )

    def test_executor_asks_for_alliance_contacts_and_its_own_mail(self):
        executor = scopes_for(TokenType.EXECUTOR)
        for scope in NOT_GATED_SCOPES["Executor"]:
            self.assertIn(scope, executor)
        before = token_with(
            set(executor)
            - NOT_GATED_SCOPES["Executor"]
            - NOT_GATED_SCOPES["Basic"]
        )
        self.assertTrue(token_satisfies_type(before, TokenType.EXECUTOR))

    def test_executor_names_each_scope_once(self):
        scopes = scopes_for(TokenType.EXECUTOR)
        self.assertEqual(len(scopes), len(set(scopes)))
        self.assertIn("esi-mail.send_mail.v1", scopes)
