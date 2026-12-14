import gzip
import io
import zipfile

from django.test import Client, SimpleTestCase
from app.test import TestCase
from app.testing import time_limit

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
    whole_number,
)
from combatlog.models import CombatLog
from .upload import MAX_LOG_BYTES, MAX_LOG_LINES, TOO_LARGE, TOO_LONG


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

    def test_name_with_from_in_it(self):
        logs = "[ 2024.09.07 14:58:50 ] (combat) 567 to Man from Mars - Pea Shooter - Hits"

        dmg_events = damage_events(parse(logs))

        self.assertEqual(1, len(dmg_events))
        self.assertEqual(567, dmg_events[0].damage)
        self.assertEqual("to", dmg_events[0].direction)
        self.assertEqual("Man from Mars", dmg_events[0].entity)

    def test_name_with_to_in_it(self):
        logs = "[ 2024.09.07 14:58:50 ] (combat) 456 from Road to Hell - Pea Shooter - Hits"

        dmg_events = damage_events(parse(logs))

        self.assertEqual(1, len(dmg_events))
        self.assertEqual(456, dmg_events[0].damage)
        self.assertEqual("from", dmg_events[0].direction)
        self.assertEqual("Road to Hell", dmg_events[0].entity)

    def test_name_that_opens_with_a_number(self):
        logs = "[ 2024.09.07 14:58:50 ] (combat) 567 to 123 from Mars - Pea Shooter - Hits"

        dmg_events = damage_events(parse(logs))

        self.assertEqual(567, dmg_events[0].damage)
        self.assertEqual("to", dmg_events[0].direction)
        self.assertEqual("123 from Mars", dmg_events[0].entity)

    def test_line_whose_amount_is_not_a_number_is_skipped(self):
        many_digits = "9" * 5000
        logs = (
            "[ 2024.09.07 14:58:50 ] (combat) 5x to Bad Guy - Pea Shooter - Hits\n"
            "[ 2024.09.07 14:58:51 ] (combat) 5 > 3 to Bad Guy - Pea Shooter - Hits\n"
            "[ 2024.09.07 14:58:52 ] (combat) 1_000 from Bad Guy - Pea Shooter - Hits\n"
            f"[ 2024.09.07 14:58:53 ] (combat) {many_digits} to Bad Guy - Pea Shooter - Hits\n"
            "[ 2024.09.07 14:58:54 ] (combat) 567 to Bad Guy - Pea Shooter - Hits\n"
        )

        dmg_events = damage_events(parse(logs))

        self.assertEqual([567], [event.damage for event in dmg_events])


class WholeNumberTest(SimpleTestCase):
    def test_digits_are_a_number(self):
        self.assertEqual(567, whole_number("567"))
        self.assertEqual(567, whole_number(" 567 "))
        self.assertEqual(0, whole_number("0"))
        self.assertEqual(999_999_999_999, whole_number("9" * 12))

    def test_anything_else_is_not(self):
        for text in ("", " ", "5x", "5.5", "+5", "-5", "1_000", "5 6", "٥"):
            with self.subTest(text=text):
                self.assertIsNone(whole_number(text))

    def test_more_digits_than_an_amount_has_is_not(self):
        self.assertIsNone(whole_number("9" * 13))
        self.assertIsNone(whole_number("9" * 5000))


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

    def test_rep_whose_amount_is_not_a_number_is_skipped(self):
        logs = (
            "[ 2024.09.07 14:58:50 ] (combat) 22x remote armor repaired to Big Duck - Tankface - Small Remote Armor Repairer II\n"
            "[ 2024.09.07 14:58:51 ] (combat) 5 5 remote shield boosted to Big Duck - Tankface - Small Remote Shield Booster II\n"
            "[ 2024.09.07 14:58:52 ] (combat) 220 remote armor repaired to Big Duck - Tankface - Small Remote Armor Repairer II\n"
        )

        rep_events = repair_events(parse(logs))

        self.assertEqual([220], [event.repaired for event in rep_events])
        self.assertEqual("armor", rep_events[0].rep_type)
        self.assertEqual("Big Duck - Tankface", rep_events[0].entity)

    def test_rep_by_someone_else(self):
        logs = "[ 2024.09.07 14:58:50 ] (combat) 220 remote armor repaired by Big Duck - Tankface - Small Remote Armor Repairer II"

        rep_events = repair_events(parse(logs))

        self.assertEqual(220, rep_events[0].repaired)
        self.assertEqual("Big Duck - Tankface", rep_events[0].entity)


FIGHT = (
    "[ 2024.01.01 09:00:00 ] (combat) 567 to [P-1]Bad Guy - Pea Shooter - Hits\n"
    "[ 2024.01.01 09:00:10 ] (combat) 456 from [P-1]Bad Guy - Pea Shooter - Hits\n"
)


def zipped(name: str, data: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, data)
    return buffer.getvalue()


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

    def test_gzip_log_is_analysed(self):
        response = self.client.post(
            "/api/combatlog", gzip.compress(FIGHT.encode()), "application/gzip"
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(567, response.json()["damage_done"])
        self.assertEqual(456, response.json()["damage_taken"])

    def test_zip_log_is_analysed(self):
        response = self.client.post(
            "/api/combatlog",
            zipped("fight.txt", FIGHT.encode()),
            "application/zip",
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(567, response.json()["damage_done"])
        self.assertEqual(456, response.json()["damage_taken"])

    def test_upload_that_inflates_past_the_limit_is_refused(self):
        """A few kilobytes that inflate to 32 MB get a 400, not the memory."""
        bomb = b"\0" * (4 * MAX_LOG_BYTES)
        uploads = (
            (gzip.compress(bomb), "application/gzip"),
            (zipped("fight.txt", bomb), "application/zip"),
        )
        for body, content_type in uploads:
            with self.subTest(content_type=content_type):
                self.assertLess(len(body), 100_000)
                with time_limit(30):
                    response = self.client.post(
                        "/api/combatlog", body, content_type
                    )
                self.assertEqual(400, response.status_code)
                self.assertEqual(TOO_LARGE, response.json()["detail"])

    def test_log_with_too_many_lines_is_refused(self):
        body = gzip.compress(b"a\n" * (MAX_LOG_LINES + 1))
        response = self.client.post("/api/combatlog", body, "application/gzip")
        self.assertEqual(400, response.status_code)
        self.assertEqual(TOO_LONG, response.json()["detail"])

    def test_upload_that_can_not_be_read_is_refused(self):
        newer_zip = bytearray(zipped("fight.txt", FIGHT.encode()))
        newer_zip[newer_zip.index(b"PK\x01\x02") + 6] = 99
        many_parts = gzip.compress(b"") * 1_000
        uploads = (
            (bytes(newer_zip), "application/zip", "not a zip file"),
            (many_parts, "application/gzip", "too many parts"),
            (FIGHT.encode(), "application/gzip", "not a gzip file"),
            (gzip.compress(FIGHT.encode())[:20], "application/gzip", "cut"),
            (FIGHT.encode(), "application/zip", "not a zip file"),
            (zipped("logs/", b""), "application/zip", "no log in it"),
            (b"\xff\xfe5\x006\x00", "text/plain", "not UTF-8"),
            (gzip.compress(b"\xff\xfe"), "application/gzip", "not UTF-8"),
            (b"{}", "application/json", "Content type not supported"),
        )
        for body, content_type, reason in uploads:
            with self.subTest(content_type=content_type, reason=reason):
                response = self.client.post(
                    "/api/combatlog", body, content_type
                )
                self.assertEqual(400, response.status_code)
                self.assertIn(reason, response.json()["detail"])

    def test_refused_upload_is_not_stored(self):
        response = self.client.post(
            "/api/combatlog?store=true",
            gzip.compress(b"\0" * (MAX_LOG_BYTES + 1)),
            "application/gzip",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(400, response.status_code)
        self.assertEqual(0, CombatLog.objects.count())

    def test_log_with_odd_amounts_and_names_is_analysed(self):
        """Lines the analyser can't read as damage are left out, not fatal."""
        log = (
            "[ 2024.01.01 09:00:00 ] (combat) 567 to Man from Mars - Pea Shooter - Hits\n"
            "[ 2024.01.01 09:00:10 ] (combat) 456 from Road to Hell - Pea Shooter - Hits\n"
            "[ 2024.01.01 09:00:20 ] (combat) 5x to Bad Guy - Pea Shooter - Hits\n"
            "[ 2024.01.01 09:00:30 ] (combat) 22x remote armor repaired to Big Duck - Tankface - Small Remote Armor Repairer II\n"
        )
        response = self.client.post("/api/combatlog", log, "text/plain")
        self.assertEqual(200, response.status_code)
        analysis = response.json()
        self.assertEqual(567, analysis["damage_done"])
        self.assertEqual(456, analysis["damage_taken"])
        self.assertEqual(
            ["Man from Mars", "Road to Hell"],
            [enemy["name"] for enemy in analysis["enemies"]],
        )
        self.assertEqual([], analysis["repairs"])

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
