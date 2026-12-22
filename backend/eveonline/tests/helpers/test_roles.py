"""Character roles filled in from skills, and roles set by a person."""

from unittest.mock import patch

from app.test import TestCase
from eveonline.helpers.characters import (
    fill_roles_from_skills,
    roles_for_skills,
    set_roles_by_hand,
    update_character_skills,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterSkill,
    EveCharacterTag,
    EveTag,
)

LOGISTICS_CRUISERS = 12096
MINMATAR_DREADNOUGHT = 20532
MINMATAR_CARRIER = 24314


class RolesForSkillsTests(TestCase):
    def test_each_role_is_earned_at_its_level_and_not_below(self):
        cases = {
            "dps": {12208: 3},
            "logistics": {LOGISTICS_CRUISERS: 4},
            "support": {12098: 5},
            "dread": {MINMATAR_DREADNOUGHT: 3},
            "carrier": {MINMATAR_CARRIER: 3, 23069: 4},
            "fax": {MINMATAR_CARRIER: 3, 27906: 4},
            "hauler": {20528: 3},
            "industry": {3388: 4},
        }
        for role, levels in cases.items():
            with self.subTest(role=role):
                self.assertEqual(roles_for_skills(levels), {role})
                for skill_id, level in levels.items():
                    below = {**levels, skill_id: level - 1}
                    self.assertEqual(roles_for_skills(below), set())

    def test_any_one_way_earns_a_role(self):
        self.assertEqual(roles_for_skills({29029: 1}), {"hauler"})
        for levels in ({22551: 1}, {24625: 1}, {45748: 3}):
            self.assertEqual(roles_for_skills(levels), {"industry"})

    def test_a_carrier_skill_alone_earns_neither_capital_role(self):
        self.assertEqual(roles_for_skills({MINMATAR_CARRIER: 5}), set())

    def test_no_skills_earn_nothing(self):
        self.assertEqual(roles_for_skills({}), set())


class FillRolesTests(TestCase):
    def setUp(self):
        super().setUp()
        self.tags = {
            name: EveTag.objects.create(title=name, description=name)
            for name in ("dps", "logistics", "dread")
        }
        self.character = EveCharacter.objects.create(
            character_id=1234, character_name="Teo"
        )

    def train(self, skill_id, level):
        EveCharacterSkill.objects.create(
            character=self.character,
            skill_id=skill_id,
            skill_name=str(skill_id),
            skill_points=1,
            skill_level=level,
        )

    def fill(self):
        self.character.refresh_from_db()
        return fill_roles_from_skills(
            self.character,
            EveCharacterSkill.objects.filter(character=self.character),
        )

    def roles(self):
        return set(
            EveCharacterTag.objects.filter(
                character=self.character
            ).values_list("tag__description", flat=True)
        )

    def set_by(self):
        self.character.refresh_from_db()
        return self.character.roles_set_by

    def test_skills_sync_fills_in_a_character_with_no_roles(self):
        self.train(LOGISTICS_CRUISERS, 5)
        self.train(MINMATAR_DREADNOUGHT, 4)
        with patch(
            "eveonline.helpers.characters.update.upsert_character_skills",
            return_value=False,
        ):
            update_character_skills(self.character.character_id)
        self.assertEqual(self.roles(), {"logistics", "dread"})
        self.assertEqual(self.set_by(), "skills")

    def test_roles_already_set_are_not_changed(self):
        EveCharacterTag.objects.create(
            character=self.character, tag=self.tags["dps"]
        )
        self.train(LOGISTICS_CRUISERS, 5)
        self.assertFalse(self.fill())
        self.assertEqual(self.roles(), {"dps"})
        self.assertEqual(self.set_by(), "")

    def test_roles_a_person_cleared_stay_cleared(self):
        self.train(LOGISTICS_CRUISERS, 5)
        self.assertTrue(self.fill())
        set_roles_by_hand(self.character, remove=[self.tags["logistics"].id])
        self.assertFalse(self.fill())
        self.assertEqual(self.roles(), set())
        self.assertEqual(self.set_by(), "person")

    def test_a_person_setting_roles_during_the_sync_wins(self):
        self.train(LOGISTICS_CRUISERS, 5)
        stale = EveCharacter.objects.get(pk=self.character.pk)
        set_roles_by_hand(self.character, add=[])
        self.assertFalse(
            fill_roles_from_skills(stale, EveCharacterSkill.objects.all())
        )
        self.assertEqual(self.roles(), set())

    def test_skills_that_earn_nothing_are_tried_again_later(self):
        self.assertFalse(self.fill())
        self.assertEqual(self.set_by(), "")
        self.train(LOGISTICS_CRUISERS, 4)
        self.assertTrue(self.fill())
        self.assertEqual(self.roles(), {"logistics"})

    def test_a_role_the_site_does_not_have_is_skipped(self):
        self.train(3388, 5)  # industry, which has no EveTag here
        self.assertFalse(self.fill())
        self.assertEqual(self.set_by(), "")
