"""The matching shared by the updater and the dry run."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from groups.helpers.affiliation_rules import (
    match_affiliation,
    qualifying_via,
)


def _rule(default=False, **ids):
    return {
        "affiliation": SimpleNamespace(default=default),
        "character_ids": set(),
        "corp_ids": set(),
        "alliance_ids": set(),
        "faction_ids": set(),
        **ids,
    }


PILOT = SimpleNamespace(
    character_id=1, corporation_id=2, alliance_id=3, faction_id=4
)


class AffiliationRulesTestCase(SimpleTestCase):
    def test_the_closest_list_is_the_reason(self):
        lists = {
            "character_ids": {1},
            "corp_ids": {2},
            "alliance_ids": {3},
            "faction_ids": {4},
        }
        for via, key in zip(
            ("character", "corporation", "alliance", "faction"), list(lists)
        ):
            self.assertEqual(
                qualifying_via(PILOT, _rule(default=True, **lists)), via
            )
            del lists[key]
        self.assertEqual(qualifying_via(PILOT, _rule(default=True)), "default")
        self.assertIsNone(qualifying_via(PILOT, _rule()))

    def test_the_first_matching_rule_wins(self):
        named = _rule(character_ids={1})
        rules = [_rule(), named, _rule(default=True)]
        self.assertIs(match_affiliation(PILOT, rules), named)
        self.assertIsNone(match_affiliation(PILOT, [_rule()]))
