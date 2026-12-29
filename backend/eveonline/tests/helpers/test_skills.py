import json

from django.db import connection
from django.db.models import signals
from django.test.utils import CaptureQueriesContext
from app.test import TestCase
from eveonline.models import (
    EveCharacter,
    EveCharacterSkill,
    EveCharacterSkillset,
    EveSkillset,
)
from eveonline.helpers.characters import (
    compare_skills_to_skillset,
    rebuild_character_skillsets,
)


class EveSkillsHelperTestCase(TestCase):
    """Tests for the EveSkills helpers"""

    def setUp(self):
        # disconnect signals
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_private_data",
        )

    def test_compare_skills_to_skillset(self):
        char = EveCharacter.objects.create(
            character_id=1234, character_name="Test Char"
        )
        EveCharacterSkill.objects.create(
            character=char,
            skill_id=1,
            skill_name="First",
            skill_level=3,
            skill_points=0,
        )
        skillset = EveSkillset.objects.create(
            name="Set 1",
            total_skill_points=1000000,
            skills="""
            First II
            """,
        )
        missing, progress = compare_skills_to_skillset(
            char.character_id, skillset
        )
        self.assertEqual(0, len(missing))
        self.assertEqual(100, progress)

        skillset2 = EveSkillset.objects.create(
            name="Set 2",
            total_skill_points=3000000,
            skills="""
            First II
            Second V
            """,
        )
        missing, progress = compare_skills_to_skillset(
            char.character_id,
            skillset2,
        )
        self.assertEqual(1, len(missing))

    def test_rebuild_reads_and_writes_all_skillsets_together(self):
        char = EveCharacter.objects.create(
            character_id=1235, character_name="Test Char"
        )
        other = EveCharacter.objects.create(
            character_id=1236, character_name="Other Char"
        )
        for name, level in (("First", 3), ("Second", 1)):
            EveCharacterSkill.objects.create(
                character=char,
                skill_id=level,
                skill_name=name,
                skill_level=level,
                skill_points=0,
            )
        texts = ("First III", "First II\nSecond V", "Third I", "Second I")
        skillsets = [
            EveSkillset.objects.create(
                name=text,
                total_skill_points=1,
                # Stored with digits, one skill a line.
                skills=text.replace("III", "3")
                .replace("II", "2")
                .replace("V", "5")
                .replace("I", "1"),
            )
            for text in texts
        ]
        kept = EveCharacterSkillset.objects.create(
            character=other,
            eve_skillset=skillsets[0],
            progress=1,
            missing_skills="[]",
        )
        skills = list(EveCharacterSkill.objects.filter(character=char))

        def rebuild(count):
            with CaptureQueriesContext(connection) as queries:
                rebuild_character_skillsets(char, skillsets[:count], skills)
            return len(queries)

        self.assertEqual(rebuild(1), rebuild(4))

        rows = EveCharacterSkillset.objects.filter(character=char)
        self.assertEqual(
            {
                row.eve_skillset_id: (
                    json.loads(row.missing_skills),
                    row.progress,
                )
                for row in rows
            },
            {
                s.pk: compare_skills_to_skillset(char.character_id, s)
                for s in skillsets
            },
        )
        # Rebuilt, not added to; another pilot's rows are left alone.
        self.assertEqual(rows.count(), 4)
        kept.refresh_from_db()

    def test_rebuild_with_no_skillsets(self):
        char = EveCharacter.objects.create(
            character_id=1237, character_name="Test Char"
        )
        self.assertEqual(rebuild_character_skillsets(char, [], []), 0)
