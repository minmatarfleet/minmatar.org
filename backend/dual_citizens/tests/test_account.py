"""What the flagged pilot sees and can do on their account."""

from dual_citizens.helpers import active_flag, end_flag
from dual_citizens.models import DualCitizenFlag
from dual_citizens.tests.helpers import (
    ASSOCIATE_CORP,
    NPC_CORP,
    OTHER_ALLIANCE,
    OTHER_CORP,
    OUR_CORP,
    DualCitizenTestCase,
)
from eveonline.helpers.characters import (
    set_primary_character,
    user_primary_character,
)
from eveonline.helpers.characters.affiliations import (
    update_character_with_affiliations,
)
from eveonline.models import EveTag, EveCharacterTag
from notifications.models import NotificationDelivery
from notifications.types.dual_citizens import FLAGGED_KEY, NOT_ONE_KEY

ME = "/api/dual-citizens/me"


class DualCitizenAccountTestCase(DualCitizenTestCase):
    def me(self):
        response = self.client.get(ME, **self.headers)
        self.assertEqual(200, response.status_code)
        return response.json()

    def link(self, character_id):
        return self.client.post(
            f"{ME}/character",
            {"character_id": character_id},
            content_type="application/json",
            **self.headers,
        )

    def answer(self, text):
        return self.client.post(
            f"{ME}/answer",
            {"answer": text},
            content_type="application/json",
            **self.headers,
        )

    def test_nothing_is_asked_without_a_flag(self):
        self.make_other()
        body = self.me()
        self.assertFalse(body["flagged"])
        self.assertIsNone(body["suggested"])
        self.assertEqual(400, self.link(2).status_code)
        self.assertEqual(400, self.answer("No").status_code)

    def test_signed_out_is_refused(self):
        self.assertEqual(401, self.client.get(ME).status_code)

    def test_the_pilot_never_reads_who_flagged_them_or_why(self):
        self.flag(reason="Secret reason", by=self.user)
        response = self.client.get(ME, **self.headers)
        self.assertTrue(response.json()["flagged"])
        self.assertNotIn("Secret", response.content.decode())

    def test_one_dm_and_one_flag_when_flagged_twice(self):
        self.assertIsNotNone(self.flag())
        self.assertIsNone(self.flag())
        sent = NotificationDelivery.objects.filter(
            notification_type=FLAGGED_KEY
        )
        self.assertEqual(1, sent.count())
        self.assertIn("/account/", sent.get().payload["discord_link"]["url"])

    def test_flagged_again_after_it_ended(self):
        end_flag(self.flag(), DualCitizenFlag.Ending.REMOVED)
        self.assertIsNotNone(self.flag())
        self.assertEqual(2, self.user.dual_citizen_flags.count())

    def test_a_character_in_another_group_is_suggested(self):
        self.make_pilot(self.user, 3, "Aaa Npc", NPC_CORP)
        self.make_pilot(self.user, 4, "Aab Builder", ASSOCIATE_CORP)
        self.make_pilot(self.user, 5, "Aac No Alliance", OTHER_CORP)
        self.make_pilot(self.user, 6, "Aad Unknown", None)
        self.make_other()
        self.flag()
        self.assertEqual("Kell Varo", self.me()["suggested"]["character_name"])

    def test_an_applicants_main_isnt_suggested(self):
        """It's usually in the corporation they are leaving."""
        self.main.corporation_id = OTHER_CORP
        self.main.save()
        self.flag()
        self.assertIsNone(self.me()["suggested"])
        self.make_pilot(self.user, 3, "With Us", OUR_CORP)
        self.assertEqual(1, self.me()["suggested"]["character_id"])

    def test_linking_keeps_the_main_and_settles_the_ask(self):
        self.make_other()
        self.flag()
        response = self.link(2)
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual("Kell Varo", body["linked"]["character_name"])
        self.assertIsNone(body["suggested"])
        self.assertEqual(self.main, user_primary_character(self.user))

    def test_our_own_characters_cant_be_linked(self):
        self.flag()
        self.make_pilot(self.user, 4, "Builder", ASSOCIATE_CORP)
        for character_id in (1, 4):
            response = self.link(character_id)
            self.assertEqual(400, response.status_code)
            self.assertIn("is in Minmatar Fleet", response.json()["detail"])
        self.assertIsNone(self.me()["linked"])

    def test_someone_elses_character_cant_be_linked(self):
        self.make_other(self.make_user("other", 1002))
        self.flag()
        self.assertEqual(404, self.link(2).status_code)

    def test_a_ceos_own_answer_goes_to_who_flagged_them(self):
        self.corporation.ceo = self.main
        self.corporation.save()
        director = self.make_user("director", 1004)
        self.flag(by=director)
        self.assertTrue(self.answer("I left.").json()["answered"])
        sent = NotificationDelivery.objects.get(notification_type=NOT_ONE_KEY)
        self.assertEqual(director, sent.user)

    def test_the_answer_goes_to_the_ceo_once(self):
        ceo = self.make_user("ceo", 1003)
        self.corporation.ceo = self.make_pilot(ceo, 9, "Edda", OUR_CORP)
        self.corporation.save()
        self.flag()
        self.assertEqual(400, self.answer("   ").status_code)
        self.assertEqual(422, self.answer("x" * 501).status_code)
        response = self.answer("I left.\n@everyone **hi**")
        self.assertTrue(response.json()["answered"])
        self.assertTrue(response.json()["flagged"])
        self.assertEqual(400, self.answer("Again").status_code)
        sent = NotificationDelivery.objects.get(notification_type=NOT_ONE_KEY)
        self.assertEqual(ceo, sent.user)
        self.assertEqual(
            "Member Pilot says they aren't a dual citizen",
            sent.payload["title"],
        )
        self.assertIn(
            "> I left.\n> @everyone", sent.payload["discord_message"]
        )
        self.assertNotIn("**hi**", sent.payload["discord_message"])
        self.assertTrue(sent.payload["url"].endswith("/test-corp/#members"))

    def test_a_linked_pilot_can_say_they_arent_one(self):
        """A leader may have linked the wrong character for them."""
        ceo = self.make_user("ceo", 1003)
        self.corporation.ceo = self.make_pilot(ceo, 9, "Edda", OUR_CORP)
        self.corporation.save()
        self.make_other()
        self.flag(link_known=True)
        self.assertEqual("Kell Varo", self.me()["linked"]["character_name"])
        self.assertTrue(self.answer("My brother's").json()["answered"])
        self.assertEqual(400, self.answer("Again").status_code)
        # Linking one after all settles it, and a new answer is heard.
        self.link(2)
        self.assertFalse(self.me()["answered"])
        self.assertTrue(self.answer("I left them").json()["answered"])
        self.assertEqual("I left them", active_flag(self.user).open_answer)

    def test_the_answer_is_kept_without_a_ceo_on_the_site(self):
        self.flag()
        self.assertEqual(200, self.answer("I left").status_code)
        self.assertEqual("I left", active_flag(self.user).answer)

    def test_a_linked_character_on_another_account_is_asked_for_again(self):
        other = self.make_other()
        self.flag()
        self.link(2)
        other.user = self.make_user("buyer", 1004)
        other.save()
        body = self.me()
        self.assertTrue(body["flagged"])
        self.assertIsNone(body["linked"])

    def test_a_linked_character_cant_be_removed_or_need_roles(self):
        self.make_other()
        self.flag()
        self.link(2)
        EveCharacterTag.objects.create(
            character=self.main, tag=EveTag.objects.create(title="Tackle")
        )
        rows = self.client.get(
            "/api/eveonline/characters/summary", **self.headers
        ).json()["characters"]
        row = next(r for r in rows if r["character_id"] == 2)
        self.assertTrue(row["is_dual_citizen"])
        self.assertNotIn("NO_TAGS", row["flags"])
        self.login(2, "Kell Varo")
        remove = "/api/eveonline/characters/2"
        response = self.client.delete(remove, **self.headers)
        self.assertEqual(403, response.status_code)
        self.assertIn("dual citizen", response.json()["detail"])
        end_flag(active_flag(self.user), DualCitizenFlag.Ending.REMOVED)
        response = self.client.delete(remove, **self.headers)
        self.assertEqual(200, response.status_code)

    def test_the_flag_ends_when_the_linked_character_joins_us(self):
        self.make_other()
        self.flag()
        self.link(2)
        update_character_with_affiliations(2, OTHER_CORP + 1, OTHER_ALLIANCE)
        self.assertIsNotNone(active_flag(self.user))
        update_character_with_affiliations(
            2, OUR_CORP, self.alliance.alliance_id
        )
        self.assertIsNone(active_flag(self.user))
        self.assertEqual(
            DualCitizenFlag.Ending.JOINED,
            self.user.dual_citizen_flags.get().ending,
        )

    def test_another_character_joining_us_doesnt_end_the_flag(self):
        alt = self.make_other(character_id=3, name="Alt")
        self.flag()
        update_character_with_affiliations(
            alt.character_id, OUR_CORP, self.alliance.alliance_id
        )
        self.assertIsNotNone(active_flag(self.user))

    def test_a_character_can_be_main_and_linked(self):
        """Linking never changes the main, whichever it is."""
        other = self.make_other()
        set_primary_character(self.user, other)
        self.flag()
        self.assertEqual(200, self.link(2).status_code)
        self.assertEqual(other, user_primary_character(self.user))
