import gzip
import io
import zipfile
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, SimpleTestCase
from app.test import TestCase
from app.testing import time_limit

from fleets.tests import (
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)

from combatlog.models import CombatLog
from combatlog.router import MAX_LOG_BYTES
from .combatlog import (
    DamageEvent,
    LogEvent,
    character_name,
    damage_events,
    parse,
    parse_line,
    strip_html,
    total_damage,
    update_location,
    repair_events,
)


class ParseCombatLogTest(SimpleTestCase):
    def test_parse_line_combat(self):
        log_line = "[ 2024.09.07 14:58:50 ] (combat) <color=0xff00ffff><b>567</b> <color=0x77ffffff><font size=10>to</font> <b><color=0xffffffff>Angel Cartel Codebug</b><font size=10><color=0x77ffffff> - Inferno Rage Compiler Error - Hits"
        event = parse_line(log_line)
        self.assertEqual(event.event_time, "2024.09.07 14:58:50")
        self.assertEqual(event.event_type, "combat")
        self.assertEqual(
            event.text,
            "567 to Angel Cartel Codebug - Inferno Rage Compiler Error - Hits",
        )

    def test_parse_line_hint(self):
        log_line = (
            "[ 2024.09.07 13:59:17 ] (hint) Attempting to join a channel"
        )
        event = parse_line(log_line)
        self.assertEqual(event.event_time, "2024.09.07 13:59:17")
        self.assertEqual(event.event_type, "hint")
        self.assertEqual(event.text, "Attempting to join a channel")

    def test_parse_line_session(self):
        log_line = "  Session Started: 2024.09.07 13:59:16"
        event = parse_line(log_line)
        self.assertEqual(event.event_time, "")
        self.assertEqual(event.event_type, "unknown")
        self.assertEqual(event.text, "Session Started: 2024.09.07 13:59:16")

    def test_parse_logs(self):
        logs = "ABC\nXYZ"
        events = parse(logs)
        self.assertEqual(2, len(events))

    def test_parse_empty_logs(self):
        logs = ""
        events = parse(logs)
        self.assertEqual(0, len(events))

    def test_undock_location(self):
        event = parse_line(
            "[ 2024.01.01 09:00:00 ] (None) Undocking from Sys I - Moon 1 - SuperStation to Sys solar system."
        )
        location = update_location(event, "nowhere")
        self.assertEqual("Sys", location)
        self.assertEqual(location, event.location)

    def test_jump_location(self):
        event = parse_line(
            "[ 2024.01.01 09:00:00 ] (None) Jumping from Sys to Anywhere"
        )
        location = update_location(event, "Somewhere")
        self.assertEqual("Anywhere", location)
        self.assertEqual(location, event.location)

    def test_combat_location(self):
        event = parse_line(
            "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Inferno Rage Compiler Error - Hits"
        )
        location = update_location(event, "Somewhere")
        self.assertEqual("Somewhere", location)
        self.assertEqual(location, event.location)

    def test_character_name(self):
        log = (
            "------------------------------------------------------------\n"
            "Gamelog\n"
            "Listener: EvePlayer 123\n"
            "Session Started: 2024.01.01 09:00:00\n"
            "------------------------------------------------------------\n"
            "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Inferno Rage Compiler Error - Hits\n"
        )
        events = parse(log)

        self.assertEqual(6, len(events))
        self.assertEqual("EvePlayer 123", character_name(events))


class StripHtmlTest(SimpleTestCase):
    def test_strip_html_basic(self):
        stripped = strip_html("hello <b>world</b>")
        self.assertEqual("hello world", stripped)

    def test_strip_html_no_tags(self):
        stripped = strip_html("hello world")
        self.assertEqual("hello world", stripped)

    def test_strip_html_empty(self):
        stripped = strip_html("")
        self.assertEqual("", stripped)

    def test_strip_html_unclosed_tag_ends(self):
        """A `<` with no `>` after it used to loop forever."""
        with time_limit(5):
            self.assertEqual("<b", strip_html("<b"))
            self.assertEqual("hello <b", strip_html("hello <b"))
            self.assertEqual("567 to <b", strip_html("<b>567</b> to <b"))

    def test_strip_html_closing_bracket_before_a_tag(self):
        """A `>` earlier in the line than the tag used to loop forever."""
        with time_limit(5):
            self.assertEqual("5 > 3 hits", strip_html("5 > 3 <b>hits</b>"))
            self.assertEqual("> hits", strip_html("> <b>hits</b>"))

    def test_strip_html_stray_brackets_stay(self):
        with time_limit(5):
            self.assertEqual("a < b", strip_html("a < b"))
            self.assertEqual("a < b", strip_html("a < <i>b</i>"))
            self.assertEqual("<<", strip_html("<<<b>"))
            self.assertEqual(">>", strip_html("<b>>>"))

    def test_strip_html_long_line_of_brackets_ends(self):
        """A line as long as a 2.5 MB request body is read in one pass."""
        with time_limit(30):
            self.assertEqual("<" * 2_500_000, strip_html("<" * 2_500_000))
            self.assertEqual("", strip_html("<b>" * 800_000))
            self.assertEqual(
                "<" + "a" * 2_500_000, strip_html("<" + "a" * 2_500_000)
            )


def log_event(event_time, event_type, event_text):
    event = LogEvent()
    event.event_time = event_time
    event.event_type = event_type
    event.text = event_text
    return event


def damage_event(
    damage: int, direction: str, entity: str, weapon: str, outcome: str
) -> DamageEvent:
    event = DamageEvent()
    event.damage = damage
    event.direction = direction
    event.entity = entity
    event.weapon = weapon
    event.outcome = outcome
    return event


class DamageParseTest(SimpleTestCase):
    def test_find_damage_events(self):
        events = []
        events.append(log_event("", "combat", "123 from Rat"))
        events.append(log_event("", "combat", "345 to Rat"))
        events.append(log_event("", "peace", "collaborating"))

        dmg_events = damage_events(events)

        self.assertEqual(2, len(dmg_events))

    def test_total_damage_done(self):
        events = []
        events.append(log_event("", "combat", "120 to Rat"))
        events.append(log_event("", "combat", "140 to Rat"))
        events.append(log_event("", "combat", "125 from Rat"))
        events.append(log_event("", "combat", "155 from Rat"))

        dmg_events = damage_events(events)

        self.assertEqual(4, len(dmg_events))

        dmg_done, dmg_taken = total_damage(dmg_events)

        self.assertEqual(260, dmg_done)
        self.assertEqual(280, dmg_taken)

    def test_damage_parse(self):
        events = []
        events.append(
            log_event("", "combat", "120 from Rat - Sharp Teeth - Hits")
        )

        dmg_events = damage_events(events)

        self.assertEqual(120, dmg_events[0].damage)
        self.assertEqual("from", dmg_events[0].direction)
        self.assertEqual("Rat", dmg_events[0].entity)
        self.assertEqual("Sharp Teeth", dmg_events[0].weapon)
        self.assertEqual("Hits", dmg_events[0].outcome)

    def test_parse_hyphen_names(self):
        """Verify that log entries with hyphens in names work OK"""

        logs = "[ 2024.09.07 14:58:50 ] (combat) 567 to [P-1]Bad Guy - Inferno Rage Compiler Error - Hits"

        events = parse(logs)
        dmg_events = damage_events(events)
        self.assertEqual(1, len(dmg_events))

        event = dmg_events[0]

        self.assertEqual(567, event.damage)
        self.assertEqual("to", event.direction)
        self.assertEqual("Inferno Rage Compiler Error", event.weapon)
        self.assertEqual("[P-1]Bad Guy", event.entity)

    def test_parse_cap_xfer_ignored(self):
        logs = "[ 2024.09.07 14:58:50 ] (combat) 567 remote capacitor transmitted to YourFriend"

        events = parse(logs)
        self.assertEqual(1, len(events))

        dmg_events = damage_events(events)
        self.assertEqual(0, len(dmg_events))


class RemoteRepsParseTest(SimpleTestCase):

    def test_parse_armor_rep(self):
        logs = "[ 2024.09.07 14:58:50 ] (combat) 220 remote armor repaired to Big Duck - Tankface - Small Remote Armor Repairer II"

        events = parse(logs)
        rep_events = repair_events(events)

        self.assertEqual(1, len(rep_events))
        event = rep_events[0]
        self.assertEqual(220, event.repaired)
        self.assertEqual("armor", event.rep_type)
        self.assertEqual("Big Duck - Tankface", event.entity)
        self.assertEqual("Small Remote Armor Repairer II", event.module)

    def test_repairs_received_are_not_repairs_done(self):
        for what in ("armor repaired", "shield boosted"):
            logs = (
                "[ 2024.09.07 14:58:50 ] (combat) 220 remote "
                f"{what} by Big Duck - Small Remote Repairer II"
            )
            self.assertEqual([], repair_events(parse(logs)))
            self.assertEqual([], damage_events(parse(logs)))

    def test_parse_shield_rep(self):
        logs = "[ 2024.09.07 14:58:50 ] (combat) 50 remote shield boosted to Red Muppet - Wolf NANO - Small Remote Shield Booster II"

        events = parse(logs)
        rep_events = repair_events(events)

        self.assertEqual(1, len(rep_events))
        event = rep_events[0]
        self.assertEqual(50, event.repaired)
        self.assertEqual("shield", event.rep_type)
        self.assertEqual("Red Muppet - Wolf NANO", event.entity)
        self.assertEqual("Small Remote Shield Booster II", event.module)

    def test_parse_shield_rep_2(self):
        logs = "[ 2024.12.12 02:57:43 ] (combat) 488 remote shield boosted to Scythe [NANO] [ABC]  [Big Duck] - - Medium S95a Scoped Remote Shield Booster"

        events = parse(logs)
        rep_events = repair_events(events)

        self.assertEqual(1, len(rep_events))
        event = rep_events[0]
        self.assertEqual(488, event.repaired)
        self.assertEqual("shield", event.rep_type)
        self.assertEqual("Scythe [NANO] [ABC]  [Big Duck] -", event.entity)
        self.assertEqual(
            "Medium S95a Scoped Remote Shield Booster", event.module
        )


class CombatLogRouterTest(TestCase):
    """Test the CombatLog API endpoints"""

    def setUp(self):
        self.client = Client()

        super().setUp()

    def test_analyse_log_endpoint(self):
        log = (
            "------------------------------------------------------------\n"
            "Gamelog\n"
            "Listener: EvePlayer 123\n"
            "Session Started: 2024.01.01 09:00:00\n"
            "------------------------------------------------------------\n"
            "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Inferno Rage Compiler Error - Hits\n"
            "[ 2024.01.01 09:00:10 ] (combat) 456 from [P-1]Bad Guy - Pea Shooter - Hits\n"
        )
        response = self.client.post("/api/combatlog", log, "text/plain")
        self.assertEqual(200, response.status_code)
        analysis = response.json()
        self.assertEqual(7, analysis["logged_events"])
        self.assertEqual(567, analysis["damage_done"])
        self.assertEqual(456, analysis["damage_taken"])

    def test_log_with_an_unclosed_tag_is_analysed(self):
        """A log line whose tag never closes gets an answer, signed in or not."""
        log = (
            "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Pea Shooter - Hits\n"
            "[ 2024.01.01 09:00:10 ] (combat) <b\n"
            "[ 2024.01.01 09:00:20 ] (combat) <b>456</b> from Bad > Guy <b>- Pea Shooter</b> - Hits\n"
        )
        with time_limit(30):
            response = self.client.post("/api/combatlog", log, "text/plain")
        self.assertEqual(200, response.status_code)
        analysis = response.json()
        self.assertEqual(3, analysis["logged_events"])
        self.assertEqual(567, analysis["damage_done"])
        self.assertEqual(456, analysis["damage_taken"])

    LINE = "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Pea Shooter - Hits\n"

    @staticmethod
    def _zip(text):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("log.txt", text)
        return buffer.getvalue()

    def test_zip_and_gzip_logs_are_unpacked(self):
        for body, content_type in (
            (self._zip(self.LINE), "application/zip"),
            (gzip.compress(self.LINE.encode()), "application/gzip"),
        ):
            response = self.client.post("/api/combatlog", body, content_type)
            self.assertEqual(200, response.status_code, content_type)
            self.assertEqual(567, response.json()["damage_done"])

    @patch("combatlog.router.MAX_LOG_BYTES", 1000)
    def test_a_log_too_large_once_unpacked_is_refused(self):
        text = self.LINE * 50  # well over the patched 1,000 bytes
        for body, content_type in (
            (self._zip(text), "application/zip"),
            (gzip.compress(text.encode()), "application/gzip"),
        ):
            response = self.client.post("/api/combatlog", body, content_type)
            self.assertEqual(400, response.status_code, content_type)
            self.assertIn("too large", response.json()["detail"])

    @patch("combatlog.router.MAX_LOG_BYTES", 1000)
    def test_a_log_exactly_at_the_cap_is_analysed(self):
        text = "x" * 1000
        response = self.client.post(
            "/api/combatlog", gzip.compress(text.encode()), "application/gzip"
        )
        self.assertEqual(200, response.status_code)

    def test_an_unreadable_archive_is_refused(self):
        empty_zip = io.BytesIO()
        with zipfile.ZipFile(empty_zip, "w"):
            pass
        for body, content_type in (
            (b"not a zip", "application/zip"),
            (empty_zip.getvalue(), "application/zip"),
            (b"not gzip", "application/gzip"),
            (gzip.compress(self.LINE.encode())[:20], "application/gzip"),
        ):
            response = self.client.post("/api/combatlog", body, content_type)
            self.assertEqual(400, response.status_code, body[:12])

    def test_save_logs(self):
        log = "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Inferno Rage Compiler Error - Hits\n"
        response = self.client.post(
            "/api/combatlog?store=true",
            log,
            "text/plain",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)

        response = self.client.get(
            "/api/combatlog",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        logs = response.json()
        self.assertEqual(1, len(logs))

        log_id = logs[0]["id"]

        response = self.client.get(
            f"/api/combatlog/{log_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)

        response = self.client.delete(
            f"/api/combatlog/{log_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)


class CombatLogLimitsTest(TestCase):
    """Uploads are bounded, and stored logs only link to what the pilot may use."""

    LINE = "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Pea Shooter - Hits\n"

    def _post(self, body, query="", content_type="text/plain", token=True):
        extra = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"} if token else {}
        return self.client.post(
            f"/api/combatlog{query}", body, content_type, **extra
        )

    def setUp(self):
        super().setUp()
        self.client = Client()

    @patch("combatlog.combatlog.MAX_LOG_LINES", 100)
    def test_a_log_with_too_many_lines_is_refused_before_parsing(self):
        with patch("combatlog.router.analyze_parsed_log") as analyze:
            response = self._post(
                gzip.compress(("\n" * 100).encode()),
                content_type="application/gzip",
                token=False,
            )
        self.assertEqual(400, response.status_code)
        analyze.assert_not_called()

    @patch("combatlog.combatlog.MAX_LOG_LINES", 100)
    def test_a_text_log_with_too_many_lines_is_refused(self):
        response = self._post(self.LINE * 100, token=False)
        self.assertEqual(400, response.status_code)

    @patch("combatlog.combatlog.MAX_LOG_LINES", 100)
    def test_a_log_just_under_the_line_cap_is_analysed(self):
        response = self._post(self.LINE * 99, token=False)
        self.assertEqual(200, response.status_code)
        self.assertEqual(99 * 567, response.json()["damage_done"])

    def test_the_real_sample_log_is_still_analysed(self):
        with open("combatlog/testdata/PveTest.txt", encoding="utf-8") as f:
            text = f.read()
        response = self._post(text, token=False)
        self.assertEqual(200, response.status_code)

    @patch("combatlog.router.MAX_LOG_BYTES", 1000)
    def test_a_plain_text_log_over_the_byte_cap_is_refused(self):
        response = self._post(self.LINE * 50, token=False)
        self.assertEqual(400, response.status_code)

    def test_the_default_byte_cap_is_a_few_megabytes(self):
        self.assertLessEqual(MAX_LOG_BYTES, 16 * 1024 * 1024)

    @patch("combatlog.router.MAX_STORED_LOGS", 2)
    def test_a_pilot_cannot_store_more_logs_than_the_quota(self):
        for _ in range(2):
            self.assertEqual(
                200, self._post(self.LINE, "?store=true").status_code
            )
        response = self._post(self.LINE, "?store=true")
        self.assertEqual(400, response.status_code)
        self.assertEqual(2, CombatLog.objects.count())
        # Analysing without storing is unaffected.
        self.assertEqual(200, self._post(self.LINE, token=False).status_code)

    @patch("combatlog.router.MAX_STORED_BYTES", 150)
    def test_a_pilot_cannot_store_more_text_than_the_quota(self):
        self.assertEqual(200, self._post(self.LINE, "?store=true").status_code)
        self.assertEqual(
            400, self._post(self.LINE * 2, "?store=true").status_code
        )

    def test_another_pilots_stored_logs_do_not_count(self):
        other = User.objects.create(username="other")
        CombatLog.objects.create(created_by=other, log_text="x" * 10)
        with patch("combatlog.router.MAX_STORED_LOGS", 1):
            self.assertEqual(
                200, self._post(self.LINE, "?store=true").status_code
            )

    def test_storing_against_an_unknown_fleet_is_not_found(self):
        response = self._post(self.LINE, "?fleet_id=987654")
        self.assertEqual(404, response.status_code)
        self.assertEqual(0, CombatLog.objects.count())

    def test_storing_against_an_unknown_fitting_is_not_found(self):
        response = self._post(self.LINE, "?fitting_id=987654")
        self.assertEqual(404, response.status_code)

    def test_listing_an_unknown_fleet_is_not_found(self):
        response = self.client.get(
            "/api/combatlog?fleet_id=987654",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(404, response.status_code)

    def test_a_private_fleet_the_pilot_cannot_see_looks_unknown(self):
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        fleet = make_test_fleet("Private", User.objects.create(username="fc"))
        fleet.invite_only = True
        fleet.save()
        response = self._post(self.LINE, f"?fleet_id={fleet.id}")
        self.assertEqual(404, response.status_code)
        response = self.client.get(
            f"/api/combatlog?fleet_id={fleet.id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(404, response.status_code)
        self.assertEqual(0, CombatLog.objects.count())
