"""A pilot's own characters and Readiness's skillsets by an assistant
(#3850), saved by the website's own endpoints."""

from agent_access.models import AgentChange
from agent_access.tests.test_change_tools import ChangeCase
from capabilities.models import CharacterTrainingSettings
from eveonline.helpers.characters import (
    set_primary_character,
    user_primary_character,
)
from eveonline.models import EveCharacterTag, EveSkillset, EveTag
from fittings.models import EveDoctrine, EveFitting
from learning.models import SkillPlanLink
from learning.tests.test_skill_plans import make_skills

MINE, SKILLSET = "change_my_characters", "change_skillset"


class RefusalCase(ChangeCase):
    def refused(self, because, tool, /, **args):
        result = self.result(tool, **args)[1]
        self.assertTrue(result["isError"], result)
        self.assertIn(because, result["content"][0]["text"])


class MyCharactersTest(RefusalCase):
    def setUp(self):
        super().setUp()
        self.alt = self.own_character(9002, "Second Pilot")
        set_primary_character(self.pilot, self.main)

    def test_another_character_becomes_the_main(self):
        preview = self.preview(
            MINE, character="Second Pilot", action="make_main"
        )
        self.assertEqual("First Pilot", preview["current"])
        self.assertEqual(self.main, user_primary_character(self.pilot))
        self.change(MINE, character="Second Pilot", action="make_main")
        self.assertEqual(self.alt, user_primary_character(self.pilot))

    def test_a_tag_is_added_and_removed_and_the_others_stay(self):
        scout = EveTag.objects.create(title="Scout", description="Scouts")
        cyno = EveTag.objects.create(title="Cyno", description="Lights")
        EveCharacterTag.objects.create(character=self.main, tag=cyno)
        args = {"character": "First Pilot", "tag": "scout"}
        self.change(MINE, action="add_tag", **args)
        tags = EveCharacterTag.objects.filter(character=self.main)
        self.assertEqual({scout.pk, cyno.pk}, {t.tag_id for t in tags.all()})
        self.change(MINE, action="remove_tag", **args)
        self.assertEqual([cyno.pk], [t.tag_id for t in tags.all()])

    def test_an_unknown_tag_is_refused_with_the_real_ones(self):
        EveTag.objects.create(title="Scout", description="Scouts")
        self.refused(
            "Scout",
            MINE,
            character="First Pilot",
            action="add_tag",
            tag="Titan",
        )
        self.refused(
            "needs tag", MINE, character="First Pilot", action="add_tag"
        )

    def test_characters_are_put_on_one_account_and_taken_off(self):
        self.change(
            MINE, character="First Pilot", action="move_account", account="new"
        )
        self.change(
            MINE,
            character="Second Pilot",
            action="move_account",
            account="First Pilot",
        )
        preview = self.preview(
            MINE,
            character="Second Pilot",
            action="move_account",
            account="none",
        )
        self.assertIn("with First Pilot", preview["current"])
        self.change(
            MINE,
            character="Second Pilot",
            action="move_account",
            account="none",
        )

    def test_a_full_account_takes_nobody_else(self):
        self.change(
            MINE, character="First Pilot", action="move_account", account="new"
        )
        for number, name in ((9003, "Third"), (9004, "Fourth")):
            self.own_character(number, name)
            self.change(
                MINE,
                character=name,
                action="move_account",
                account="1",
            )
        self.refused(
            "already has 3",
            MINE,
            character="Second Pilot",
            action="move_account",
            account="1",
        )

    def test_a_character_is_left_out_of_fleets_and_brought_back(self):
        left_out = CharacterTrainingSettings.objects.filter(
            character=self.alt, not_for_fleets=True
        )
        self.change(MINE, character="Second Pilot", action="not_for_fleets")
        self.assertTrue(left_out.exists())
        self.change(MINE, character="9002", action="for_fleets")
        self.assertFalse(left_out.exists())

    def test_someone_elses_character_is_not_found(self):
        self.character(self.member("other"), 9100)
        for action in ("make_main", "not_for_fleets"):
            self.refused("no character", MINE, character="9100", action=action)
        self.assertFalse(AgentChange.objects.exists())


class SkillsetTest(RefusalCase):
    def setUp(self):
        super().setUp()
        self.readiness_tribe(self.member("chief"), members=[self.pilot])
        make_skills()
        self.plan = EveSkillset.objects.create(
            name="Magic 14", skills="Gunnery 3", total_skill_points=8000
        )
        self.doctrine = EveDoctrine.objects.create(
            name="Armor", type="strategic", description="d"
        )
        self.fit = EveFitting.objects.create(
            name="Rifter", ship_id=587, eft_format="[Rifter, Rifter]"
        )

    def test_only_readiness_is_offered_it(self):
        self.assertIn(SKILLSET, self.tool_names(self.key))
        other = self.token(self.member("other"))
        self.assertNotIn(SKILLSET, self.tool_names(other))

    def test_a_skillset_is_made(self):
        args = {
            "action": "create",
            "name": "Tackle",
            "skills": "gunnery IV\nSpaceship Command 5",
        }
        self.preview(SKILLSET, **args)
        self.assertEqual(1, EveSkillset.objects.count())
        self.change(SKILLSET, **args)
        made = EveSkillset.objects.get(name="Tackle")
        self.assertEqual("Gunnery 4\nSpaceship Command 5", made.skills)
        self.refused("already", SKILLSET, **{**args, "name": "tackle"})

    def test_the_skills_change_and_the_name_stays(self):
        self.change(
            SKILLSET,
            action="edit",
            skillset="Magic 14",
            skills="Gunnery 5",
        )
        self.plan.refresh_from_db()
        self.assertEqual("Magic 14", self.plan.name)
        self.assertEqual("Gunnery 5", self.plan.skills)
        self.assertEqual(256000, self.plan.total_skill_points)
        self.change(
            SKILLSET, action="edit", skillset="Magic 14", name="Core skills"
        )
        self.plan.refresh_from_db()
        self.assertEqual("Gunnery 5", self.plan.skills)
        self.assertEqual("Core skills", self.plan.name)

    def test_bad_skills_are_refused_with_the_line(self):
        for skills, because in (
            ("Basket Weaving 5", "Unknown skill"),
            ("Gunnery 6", "1 to 5"),
            (" \n ", "at least one"),
        ):
            with self.subTest(skills=skills):
                AgentChange.objects.all().delete()
                self.refused(
                    because,
                    SKILLSET,
                    action="edit",
                    skillset="Magic 14",
                    skills=skills,
                )

    def test_a_link_shows_the_skillset_it_replaces(self):
        other = EveSkillset.objects.create(
            name="Older", skills="Gunnery 1", total_skill_points=250
        )
        SkillPlanLink.objects.create(
            plan=other, doctrine=self.doctrine, kind="required"
        )
        args = {
            "action": "link",
            "skillset": "Magic 14",
            "doctrine": "Armor",
        }
        self.assertEqual("Older", self.preview(SKILLSET, **args)["current"])
        self.change(SKILLSET, **args)
        link = SkillPlanLink.objects.get()
        self.assertEqual(self.plan, link.plan)

    def test_a_fit_is_linked_and_unlinked(self):
        args = {"skillset": "Magic 14", "fitting": "Rifter"}
        self.refused("is none", SKILLSET, action="unlink", **args)
        self.change(SKILLSET, action="link", **args)
        self.assertEqual(self.fit, SkillPlanLink.objects.get().fitting)
        self.change(SKILLSET, action="unlink", **args)
        self.assertFalse(SkillPlanLink.objects.exists())

    def test_what_the_site_would_not_link_is_refused(self):
        link = {"action": "link", "skillset": "Magic 14"}
        self.refused("not both", SKILLSET, **link)
        self.refused(
            "only for a doctrine",
            SKILLSET,
            fitting="Rifter",
            kind="recommended",
            **link,
        )
        self.plan.is_active = False
        self.plan.save()
        self.refused("retired", SKILLSET, doctrine="Armor", **link)
