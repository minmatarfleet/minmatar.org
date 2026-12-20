"""Add a booked mentor class to a calendar (#3191): no email addresses."""

from datetime import timedelta
from datetime import timezone as dt_timezone
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.test import Client, TestCase
from django.utils import timezone

from app.testing import auth_headers
from learning.mentors import calendar, service
from learning.mentors import discord as mdiscord
from learning.models import MentorClass, MentorClassTeacher, MentorRequest
from learning.tests.test_mentors import BASE, _mentor, _user


@mock.patch("learning.mentors.service.queue_dm")
@mock.patch("learning.mentors.views.can_manage", return_value=False)
@mock.patch("learning.mentors.views.can_request", return_value=True)
class MentorCalendarTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.pilot = _user("talisker", 2124705658, 11)
        self.orion = _user("orion", 93672441, 22)
        self.outsider = _user("lurker", 90000001, 33, member=False)
        self.profile = _mentor(self.orion)
        self.mc = MentorClass.objects.create(
            slug="small-gang",
            title="Small gang, part 1; roams",
            minutes=90,
            status=MentorClass.STATUS_PUBLISHED,
            author=self.orion,
        )
        MentorClassTeacher.objects.create(
            mentor_class=self.mc, mentor=self.profile
        )
        self.starts = (timezone.now() + timedelta(days=2)).replace(
            microsecond=0
        )
        self.req = MentorRequest.objects.create(
            pilot=self.pilot,
            mentor=self.profile,
            mentor_class=self.mc,
            status=MentorRequest.STATUS_BOOKED,
            starts_at=self.starts,
            bring="A Rifter, fitted",
        )

    def _ics(self, key=None):
        key = calendar.calendar_key(self.req.pk) if key is None else key
        return self.client.get(
            f"{BASE}/requests/{self.req.pk}/calendar", {"key": key}
        )

    def test_ics_needs_no_login_but_needs_the_key(self, *_):
        self.assertEqual(404, self._ics(key="nope").status_code)
        self.assertEqual(404, self._ics(key="").status_code)
        response = self._ics()
        self.assertEqual(200, response.status_code)
        self.assertTrue(response["Content-Type"].startswith("text/calendar"))
        self.assertIn("mentor-class-", response["Content-Disposition"])

    def test_ics_event_times_and_escaping(self, *_):
        body = self._ics().content.decode()
        self.assertTrue(body.startswith("BEGIN:VCALENDAR\r\n"))
        unfolded = body.replace("\r\n ", "")
        start = self.starts.astimezone(dt_timezone.utc)
        end = start + timedelta(minutes=90)
        self.assertIn(f"DTSTART:{start:%Y%m%dT%H%M%SZ}", unfolded)
        self.assertIn(f"DTEND:{end:%Y%m%dT%H%M%SZ}", unfolded)
        self.assertIn(
            r"SUMMARY:Mentor class: Small gang\, part 1\; roams", unfolded
        )
        self.assertIn(
            r"Orion teaches Talisker.\nBring: A Rifter\, fitted", unfolded
        )
        self.assertIn(
            f"UID:mentor-request-{self.req.pk}@minmatar.org", unfolded
        )
        self.assertIn("STATUS:CONFIRMED", unfolded)
        for line in body.split("\r\n"):
            self.assertLessEqual(len(line.encode()), 75)

    def test_cancelled_class_reads_cancelled(self, *_):
        self.req.status = MentorRequest.STATUS_CANCELLED
        self.req.save()
        body = self._ics().content.decode()
        self.assertIn("STATUS:CANCELLED", body)
        self.assertNotIn("BEGIN:VALARM", body)

    def test_finished_class_stays_on_the_calendar(self, *_):
        self.req.status = MentorRequest.STATUS_DONE
        self.req.save()
        self.assertIn("STATUS:CONFIRMED", self._ics().content.decode())

    def test_class_without_a_time_is_404(self, *_):
        self.req.starts_at = None
        self.req.save()
        self.assertEqual(404, self._ics().status_code)

    def test_links_only_for_the_two_pilots_and_only_when_booked(self, *_):
        links = calendar.calendar_links(self.req, "Orion", "Talisker")
        google = parse_qs(urlparse(links["google"]).query)
        start = self.starts.astimezone(dt_timezone.utc)
        self.assertEqual(
            f"{start:%Y%m%dT%H%M%SZ}/"
            f"{start + timedelta(minutes=90):%Y%m%dT%H%M%SZ}",
            google["dates"][0],
        )
        outlook = parse_qs(urlparse(links["outlook"]).query)
        self.assertEqual(f"{start:%Y-%m-%dT%H:%M:%SZ}", outlook["startdt"][0])
        ics = parse_qs(urlparse(links["ics"]).query)
        self.assertEqual(calendar.calendar_key(self.req.pk), ics["key"][0])

        self.req.status = MentorRequest.STATUS_ASKED
        self.assertIsNone(calendar.calendar_links(self.req, "a", "b"))

    def test_links_fit_a_discord_button_at_the_longest_fields(self, *_):
        self.mc.title = "Ä;" * 60
        self.req.bring = "ß," * 100
        links = calendar.calendar_links(self.req, "N" * 37, "Ö" * 37)
        for url in links.values():
            self.assertLessEqual(len(url), calendar.DISCORD_URL_LIMIT)
        for title in ("Ж" * 120, "漢" * 120, "🚀" * 120):
            self.mc.title = title
            links = calendar.calendar_links(self.req, "Ж" * 40, "漢" * 40)
            for url in links.values():
                self.assertLessEqual(len(url), calendar.DISCORD_URL_LIMIT)

    def test_me_rows_carry_links_for_the_pilot(self, *_):
        response = self.client.get(BASE, **auth_headers(self.pilot))
        self.assertEqual(200, response.status_code)
        rows = [
            row
            for row in response.json()["classes"]
            if row["id"] == self.req.pk
        ]
        self.assertTrue(rows)
        self.assertIn("calendar.ics", rows[0]["calendar"]["ics"])

    def test_booked_dm_has_a_calendar_row(self, can_request, can_manage, dm):
        del can_request, can_manage
        with self.captureOnCommitCallbacks(execute=True):
            service._send_booked(self.req)  # pylint: disable=protected-access
        payload = dm.call_args.kwargs["payload"]
        labels = [
            button["label"]
            for button in payload["components"][-1]["components"]
        ]
        self.assertEqual(
            [
                "Add to Google Calendar",
                "Add to Outlook",
                "Other calendars (.ics)",
            ],
            labels,
        )

    def test_rescheduled_dm_without_a_move_has_no_calendar_row(self, *_):
        payload = mdiscord.rescheduled_payload(
            request_id=1,
            other_name="Orion",
            other_portrait="",
            other_handle="orion",
            other_discord_id=22,
            class_title="Small gang",
            starts_at=self.starts,
            previous=self.starts,
            bring="",
            as_mentor=False,
            calendar={"google": "g", "outlook": "o", "ics": "i"},
        )
        self.assertEqual(1, len(payload["components"]))

    def test_folding_keeps_multibyte_characters_whole(self, *_):
        line = "DESCRIPTION:" + "Ö" * 80
        folded = calendar._fold(line)  # pylint: disable=protected-access
        self.assertEqual(line, "".join(part.lstrip(" ") for part in folded))
        for part in folded:
            self.assertLessEqual(len(part.encode()), 75)
