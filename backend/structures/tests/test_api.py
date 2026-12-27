import json
from datetime import datetime, timedelta

from django.test import Client
from django.contrib.auth.models import Permission
from django.utils import timezone

from app.test import TestCase
from audit.models import AuditEntry
from feed.models import FeedMonitoredSystem
from structures.models import EveStructurePing, EveStructureTimer


def _future(days=1):
    return timezone.now() + timedelta(days=days)


def _eve_time(days=1):
    """A timer in the pasted EVE format ("2026.12.07 23:20:58")."""
    return _future(days).strftime("%Y.%m.%d %H:%M:%S")


class StructureTimertests(TestCase):
    """API tests for structure timers API"""

    def setUp(self):
        # create test client
        self.client = Client()

        super().setUp()
        for system_id, name in ((30003070, "Sosala"), (30004700, "I-MGAB")):
            FeedMonitoredSystem.objects.update_or_create(
                solar_system_id=system_id,
                defaults={"name": name, "is_active": True},
            )

    def test_create_structure_timer_original(self):
        permission = Permission.objects.get(codename="add_evestructuretimer")
        self.user.user_permissions.add(permission)

        payload = {
            "selected_item_window": f"Sosala - WATERMELLON 0 m Reinforced until {_eve_time()}",
            "corporation_name": "Test",
            "state": "anchoring",
            "type": "fortizar",
        }

        response = self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(payload),
        )

        self.assertEqual(response.status_code, 200)

    def test_create_structure_timer_skyhook(self):
        permission = Permission.objects.get(codename="add_evestructuretimer")
        self.user.user_permissions.add(permission)

        payload = {
            "selected_item_window": f"Orbital Skyhook (I-MGAB VI) [RED Infrastructure inc] 100 km Reinforced until {_eve_time()}",
            "corporation_name": "Test",
            "state": "anchoring",
            "type": "fortizar",
        }

        response = self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(payload),
        )

        self.assertEqual(response.status_code, 200)

    def test_discord_skyhook_timer_keeps_planet_owner_and_raw_paste(self):
        permission = Permission.objects.get(codename="add_evestructuretimer")
        self.user.user_permissions.add(permission)
        pasted = (
            "Orbital Skyhook (I-MGAB VII) [The Legion of Spoon]\n0 m\n"
            f"Reinforced until {_eve_time()}"
        )

        # The Discord /timer form sends only the paste; the owner is optional.
        response = self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(
                {
                    "selected_item_window": pasted,
                    "corporation_name": "",
                    "state": "armor",
                    "type": "orbital_skyhook",
                }
            ),
        )

        self.assertEqual(response.status_code, 200)
        timer = EveStructureTimer.objects.get(id=response.json()["id"])
        self.assertEqual(timer.name, "Orbital Skyhook (I-MGAB VII)")
        self.assertEqual(timer.system_name, "I-MGAB")
        self.assertEqual(timer.corporation_name, "The Legion of Spoon")
        self.assertEqual(timer.selected_item_window, pasted)

    def test_create_structure_timer_structured(self):
        permission = Permission.objects.get(codename="add_evestructuretimer")
        self.user.user_permissions.add(permission)

        payload = {
            "structure_name": "Testing",
            "location": "Sosala",
            "timer": _future().isoformat(),
            "corporation_name": "Test",
            "state": "anchoring",
            "type": "fortizar",
            "selected_item_window": "",
        }

        response = self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(payload),
        )

        self.assertEqual(response.status_code, 200)

    def _post_structured(self, **overrides):
        permission = Permission.objects.get(codename="add_evestructuretimer")
        self.user.user_permissions.add(permission)
        payload = {
            "structure_name": "Testing",
            "location": "Sosala",
            "timer": _future().isoformat(),
            "corporation_name": "Test",
            "state": "anchoring",
            "type": "fortizar",
            "selected_item_window": "",
        }
        payload.update(overrides)
        return self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(payload),
        )

    def test_create_structure_timer_in_the_past_is_400(self):
        """#3451 IND-10: a past timer would never show on the board."""
        response = self._post_structured(timer="2020-01-01T00:00:00")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("2020-01-01", response.json()["detail"])
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_create_structure_timer_pasted_in_the_past_is_400(self):
        permission = Permission.objects.get(codename="add_evestructuretimer")
        self.user.user_permissions.add(permission)
        response = self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(
                {
                    "selected_item_window": (
                        "Sosala - WATERMELLON 0 m Reinforced until "
                        "2024.06.23 23:20:58"
                    ),
                    "corporation_name": "Test",
                    "state": "anchoring",
                    "type": "fortizar",
                }
            ),
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_create_structure_timer_just_out_is_allowed(self):
        response = self._post_structured(
            timer=(timezone.now() - timedelta(minutes=30)).isoformat()
        )
        self.assertEqual(response.status_code, 200, response.content)

    def test_create_structure_timer_unknown_system_is_400(self):
        """#3451 IND-11: the system must be a real solar system."""
        response = self._post_structured(location="Nowhereville")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("Nowhereville", response.json()["detail"])
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_create_structure_timer_blank_owner_is_400(self):
        response = self._post_structured(corporation_name="  ")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_create_structure_timer_duplicate_is_already_reported(self):
        """IND-11 follow-up: same structure and system, within 15 minutes of
        a timer that hasn't passed, is the same timer: 409 with that timer."""
        self.user.user_permissions.add(
            Permission.objects.get(codename="view_evestructuretimer")
        )
        when = _future()
        first = self._post_structured(timer=when.isoformat())
        self.assertEqual(first.status_code, 200, first.content)
        second = self._post_structured(
            structure_name="testing",
            location="sosala",
            timer=(when + timedelta(minutes=14)).isoformat(),
            corporation_name="Someone Else",
        )
        self.assertEqual(second.status_code, 409, second.content)
        body = second.json()
        self.assertEqual(body["detail"], "Already reported")
        self.assertEqual(body["timer"]["id"], first.json()["id"])
        self.assertEqual(EveStructureTimer.objects.count(), 1)

    def test_create_structure_timer_duplicate_hides_timer_from_non_viewer(
        self,
    ):
        """A pilot who can't view the timer board learns only that the timer
        is already reported, not its owner or fitting."""
        when = _future()
        self._post_structured(timer=when.isoformat())
        response = self._post_structured(timer=when.isoformat())
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(response.json()["detail"], "Already reported")
        self.assertIsNone(response.json()["timer"])
        self.assertEqual(EveStructureTimer.objects.count(), 1)

    def test_create_structure_timer_different_time_is_added(self):
        when = _future()
        first = self._post_structured(timer=when.isoformat())
        second = self._post_structured(
            timer=(when + timedelta(minutes=16)).isoformat()
        )
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(EveStructureTimer.objects.count(), 2)

    def test_create_structure_timer_different_system_is_added(self):
        when = _future()
        first = self._post_structured(timer=when.isoformat())
        second = self._post_structured(
            location="I-MGAB", timer=when.isoformat()
        )
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(EveStructureTimer.objects.count(), 2)

    def test_create_structure_timer_matching_a_passed_timer_is_added(self):
        """A timer that has come out no longer blocks a new report."""
        passed = EveStructureTimer.objects.create(
            name="Testing",
            system_name="Sosala",
            state="armor",
            type="fortizar",
            timer=timezone.now() - timedelta(minutes=5),
            corporation_name="Test",
        )
        response = self._post_structured(
            timer=(timezone.now() + timedelta(minutes=5)).isoformat()
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertNotEqual(response.json()["id"], passed.id)

    def test_create_structure_timer_without_permission_is_403(self):
        payload = {
            "selected_item_window": f"Sosala - WATERMELLON 0 m Reinforced until {_eve_time()}",
            "corporation_name": "Test",
            "state": "anchoring",
            "type": "fortizar",
        }

        response = self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(payload),
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "Permission denied")

    def test_verify_structure_timer_without_permission_is_403(self):
        timer = EveStructureTimer.objects.create(
            state="anchoring",
            type="fortizar",
            timer=timezone.now(),
            created_by=self.user,
            corporation_name="Test",
            system_name="Sosala",
            name="WATERMELLON",
        )

        response = self.client.post(
            f"/api/structures/timers/{timer.id}/verify",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(
                {"corporation_name": "Other", "alliance_name": "Other"}
            ),
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "Permission denied")
        timer.refresh_from_db()
        self.assertEqual(timer.corporation_name, "Test")

    def test_verify_structure_timer_returns_the_timer(self):
        self.user.user_permissions.add(
            Permission.objects.get(codename="add_evestructuretimer")
        )
        # A timer from the campaign API has no creator.
        timer = EveStructureTimer.objects.create(
            state="hull",
            type="fortizar",
            timer=timezone.now() + timedelta(hours=1),
            corporation_name="Test",
            system_name="Sosala",
            name="WATERMELLON",
        )

        response = self.client.post(
            f"/api/structures/timers/{timer.id}/verify",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(
                {"corporation_name": "Other", "alliance_name": "Other"}
            ),
        )

        self.assertEqual(200, response.status_code, response.content)
        body = response.json()
        self.assertEqual("Other", body["corporation_name"])
        self.assertEqual(self.user.id, body["updated_by"])
        self.assertIn("repair_ends", body)


class StructureTimerCorrectionTests(TestCase):
    """Edit and delete wrong timers; read the ping log."""

    def setUp(self):
        super().setUp()
        self.client = Client()
        self.timer = EveStructureTimer.objects.create(
            name="WATERMELLON",
            state="armor",
            type="fortizar",
            timer=timezone.now() + timezone.timedelta(days=1),
            system_name="Sosala",
            corporation_name="Wrong Corp",
        )
        self.headers = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def grant(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="change_evestructuretimer",
                content_type__app_label="structures",
            )
        )

    def patch(self, data):
        return self.client.patch(
            f"/api/structures/timers/{self.timer.id}",
            data=json.dumps(data),
            content_type="application/json",
            **self.headers,
        )

    def test_everything_needs_the_feature(self):
        self.assertEqual(403, self.patch({"name": "x"}).status_code)
        deleted = self.client.delete(
            f"/api/structures/timers/{self.timer.id}", **self.headers
        )
        self.assertEqual(403, deleted.status_code)
        pings = self.client.get("/api/structures/pings", **self.headers)
        self.assertEqual(403, pings.status_code)
        self.assertTrue(
            EveStructureTimer.objects.filter(id=self.timer.id).exists()
        )

    def test_edit_changes_fields_and_is_audited(self):
        self.grant()
        response = self.patch(
            {"corporation_name": "Right Corp", "state": "hull"}
        )
        self.assertEqual(200, response.status_code)
        self.timer.refresh_from_db()
        self.assertEqual("Right Corp", self.timer.corporation_name)
        self.assertEqual("hull", self.timer.state)
        self.assertEqual(self.user, self.timer.updated_by)
        entry = AuditEntry.objects.get()
        self.assertEqual(self.user, entry.user)
        self.assertIn("Right Corp", entry.summary)

    def test_edit_with_no_changes_writes_no_audit(self):
        self.grant()
        self.assertEqual(200, self.patch({"name": "WATERMELLON"}).status_code)
        self.assertFalse(AuditEntry.objects.exists())

    def test_edit_rejects_blank_name_and_unknown_timer(self):
        self.grant()
        self.assertEqual(400, self.patch({"name": "  "}).status_code)
        missing = self.client.patch(
            "/api/structures/timers/9999",
            data=json.dumps({"name": "x"}),
            content_type="application/json",
            **self.headers,
        )
        self.assertEqual(404, missing.status_code)

    def test_delete_removes_the_timer_and_is_audited(self):
        self.grant()
        response = self.client.delete(
            f"/api/structures/timers/{self.timer.id}", **self.headers
        )
        self.assertEqual(204, response.status_code)
        self.assertFalse(EveStructureTimer.objects.exists())
        entry = AuditEntry.objects.get()
        self.assertIn("Deleted timer", entry.summary)
        # Listed under Admin › Changes.
        self.assertEqual("structure_timers", entry.screen)

    def test_a_reason_goes_to_the_audit_log_only(self):
        self.grant()
        response = self.patch(
            {"state": "hull", "reason": "  Wrong state on the paste  "}
        )
        self.assertEqual(200, response.status_code)
        self.assertNotIn("reason", response.json())
        summary = AuditEntry.objects.get().summary
        self.assertTrue(summary.endswith("Reason: Wrong state on the paste"))
        self.assertNotIn("reason '", summary)

    def test_a_reason_alone_changes_nothing(self):
        self.grant()
        self.assertEqual(
            200, self.patch({"reason": "just looking"}).status_code
        )
        self.assertFalse(AuditEntry.objects.exists())

    def test_delete_records_the_reason(self):
        self.grant()
        response = self.client.delete(
            f"/api/structures/timers/{self.timer.id}?reason=Duplicate",
            **self.headers,
        )
        self.assertEqual(204, response.status_code)
        self.assertIn("Reason: Duplicate", AuditEntry.objects.get().summary)

    def test_pings_can_be_filtered_to_failures(self):
        self.grant()
        EveStructurePing.objects.create(
            notification_id=1,
            notification_type="StructureUnderAttack",
            summary="ok",
            discord_success=True,
        )
        EveStructurePing.objects.create(
            notification_id=2,
            notification_type="StructureUnderAttack",
            summary="bad",
            discord_success=False,
        )
        both = self.client.get("/api/structures/pings", **self.headers)
        self.assertEqual(2, len(both.json()))
        failed = self.client.get(
            "/api/structures/pings?failed_only=true", **self.headers
        )
        self.assertEqual(["bad"], [p["summary"] for p in failed.json()])


class StructureTimerBadPasteTest(StructureTimertests):
    """The timer endpoint answers 400 to a paste it cannot read, never 500."""

    def _paste(self, text, **extra):
        permission = Permission.objects.get(codename="add_evestructuretimer")
        self.user.user_permissions.add(permission)
        payload = {
            "selected_item_window": text,
            "corporation_name": "Test",
            "state": "anchoring",
            "type": "fortizar",
            **extra,
        }
        return self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            content_type="application/json",
            data=json.dumps(payload),
        )

    def test_unreadable_pastes_are_400(self):
        for text in (
            "",
            "Orbital Skyhook with nothing else",
            "no separator at all",
            "Sosala - X\n0 m\nReinforced",
        ):
            self.assertEqual(400, self._paste(text).status_code, text)

    def test_an_oversize_paste_is_refused(self):
        response = self._paste("x" * 5000)
        self.assertEqual(422, response.status_code)
        response = self._paste("Sosala - X", corporation_name="c" * 256)
        self.assertEqual(422, response.status_code)


class ActiveTimersRepairWindowTest(StructureTimertests):
    """The active board keeps a lapsed timer until the structure repairs."""

    def _timer(self, name, minutes, structure_type="fortizar", state="armor"):
        return EveStructureTimer.objects.create(
            name=name,
            state=state,
            type=structure_type,
            timer=timezone.now() + timedelta(minutes=minutes),
            system_name="Sosala",
            corporation_name="Test",
        )

    def _active(self):
        self.user.user_permissions.add(
            Permission.objects.get(codename="view_evestructuretimer")
        )
        response = self.client.get(
            "/api/structures/timers?active=true",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        return {t["name"]: t for t in response.json()}

    def test_lapsed_timers_stay_until_they_repair(self):
        self._timer("coming", 30)
        self._timer("armor out", -10)
        self._timer("armor repaired", -20)
        self._timer("hull out", -25, state="hull")
        self._timer("hull repaired", -35, state="hull")
        self._timer("skyhook out", -10, structure_type="orbital_skyhook")
        self._timer("skyhook repaired", -20, structure_type="orbital_skyhook")
        self._timer("unanchored", -1, state="unanchoring")

        timers = self._active()

        self.assertEqual(
            {"coming", "armor out", "hull out", "skyhook out"}, set(timers)
        )

    def test_repair_ends_follows_the_type_and_state(self):
        armor = self._timer("armor", -5)
        skyhook = self._timer("skyhook", -5, structure_type="orbital_skyhook")

        timers = self._active()

        self.assertAlmostEqual(
            armor.timer + timedelta(minutes=15),
            datetime.fromisoformat(timers["armor"]["repair_ends"]),
            delta=timedelta(milliseconds=1),
        )
        self.assertAlmostEqual(
            skyhook.timer + timedelta(minutes=15),
            datetime.fromisoformat(timers["skyhook"]["repair_ends"]),
            delta=timedelta(milliseconds=1),
        )

    def test_all_timers_still_lists_repaired_ones(self):
        self._timer("long gone", -24 * 60)
        self.user.user_permissions.add(
            Permission.objects.get(codename="view_evestructuretimer")
        )
        response = self.client.get(
            "/api/structures/timers?active=false",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(["long gone"], [t["name"] for t in response.json()])


class TimerFromDiscordBotTests(TestCase):
    """/timer in Discord: the bot submits for the member who ran it, and the
    API checks that member's rights, not the bot's."""

    def setUp(self):
        super().setUp()
        FeedMonitoredSystem.objects.update_or_create(
            solar_system_id=30003070,
            defaults={"name": "Sosala", "is_active": True},
        )
        # pylint: disable=import-outside-toplevel
        from django.contrib.auth.models import User

        from app.testing import make_token
        from discord.models import DiscordUser
        from users.test_service_account import grant_service_account

        self.bot = User.objects.create_user(username="bot", password="x")
        grant_service_account(self.bot)
        # The bot itself may add timers: the member's rights must decide.
        self.bot.user_permissions.add(
            Permission.objects.get(codename="add_evestructuretimer")
        )
        self.bot_token = make_token(self.bot)
        self.member = User.objects.create_user(username="member", password="x")
        DiscordUser.objects.create(
            id=111, discord_tag="member", user=self.member
        )

    def _post(self, token, **extra):
        payload = {
            "selected_item_window": (
                f"Sosala - WATERMELLON 0 m Reinforced until {_eve_time()}"
            ),
            "corporation_name": "Test",
            "state": "armor",
            "type": "fortizar",
            **extra,
        }
        return self.client.post(
            "/api/structures/timers",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            content_type="application/json",
            data=json.dumps(payload),
        )

    def test_member_with_timer_rights_creates_through_the_bot(self):
        self.member.user_permissions.add(
            Permission.objects.get(codename="add_evestructuretimer")
        )
        response = self._post(self.bot_token, discord_user_id=111)
        self.assertEqual(response.status_code, 200, response.content)
        timer = EveStructureTimer.objects.get()
        self.assertEqual(timer.created_by, self.member)

    def test_member_without_timer_rights_is_refused(self):
        response = self._post(self.bot_token, discord_user_id=111)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_unlinked_discord_user_is_told_to_link(self):
        response = self._post(self.bot_token, discord_user_id=999)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertIn("Link your Discord account", response.json()["detail"])
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_an_inactive_linked_member_is_refused(self):
        self.member.user_permissions.add(
            Permission.objects.get(codename="add_evestructuretimer")
        )
        self.member.is_active = False
        self.member.save()
        response = self._post(self.bot_token, discord_user_id=111)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual("Permission denied", response.json()["detail"])
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_a_superuser_naming_someone_else_is_still_themselves(self):
        """Only the bot's own permission lets a caller act for a member;
        the superuser and staff fallbacks don't."""
        self.member.user_permissions.add(
            Permission.objects.get(codename="add_evestructuretimer")
        )
        self.make_superuser()
        response = self._post(self.token, discord_user_id=111)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(EveStructureTimer.objects.get().created_by, self.user)

    def test_staff_naming_someone_else_is_still_themselves(self):
        self.member.user_permissions.add(
            Permission.objects.get(codename="add_evestructuretimer")
        )
        self.user.is_staff = True
        self.user.save()
        response = self._post(self.token, discord_user_id=111)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_a_member_naming_someone_else_is_still_themselves(self):
        """discord_user_id from anyone but the bot is ignored."""
        self.member.user_permissions.add(
            Permission.objects.get(codename="add_evestructuretimer")
        )
        response = self._post(self.token, discord_user_id=111)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(EveStructureTimer.objects.exists())
