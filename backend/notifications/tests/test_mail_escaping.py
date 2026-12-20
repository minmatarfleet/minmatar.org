from django.test import SimpleTestCase

from notifications.types.tasks import render_assigned, render_reminder


class TaskMailEscapingTestCase(SimpleTestCase):
    def test_text_a_leader_typed_is_escaped_in_the_mail(self):
        payload = render_reminder(
            {"leader": "Lead", "title": '<a href="https://x.example">Pay</a>'}
        )
        body = payload["eve_mail_body"]
        self.assertNotIn("<a", body)
        self.assertIn("&lt;a href", body)

    def test_the_mails_own_line_breaks_stay(self):
        payload = render_assigned(
            {"author": "<b>A</b>", "title": "T", "when": "Friday"}
        )
        self.assertNotIn("<b>", payload["eve_mail_body"])
        payload = render_reminder({"leader": "L", "title": "line\nbreak"})
        self.assertIn("line<br>break", payload["eve_mail_body"])
