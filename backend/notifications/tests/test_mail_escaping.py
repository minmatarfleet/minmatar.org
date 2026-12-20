from django.test import SimpleTestCase

from notifications.types.industry import (
    render_order_assignment,
    render_order_created,
)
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


class IndustryMailEscapingTestCase(SimpleTestCase):
    NAME = '<a href="https://x.example">Click</a>'

    def test_order_created_mail_escapes_item_names(self):
        body = render_order_created(
            {"order_id": 7, "items": [f"2× {self.NAME}"]}
        )["eve_mail_body"]
        self.assertNotIn("<a href", body)
        self.assertIn("&lt;a href", body)

    def test_assignment_mail_escapes_item_and_helper_names(self):
        body = render_order_assignment(
            {
                "order_id": 7,
                "assignment_id": 1,
                "item_id": 2,
                "item_name": self.NAME,
                "quantity": 3,
                "coordinators": [
                    {"character_name": self.NAME, "kind": "blueprints"}
                ],
            }
        )["eve_mail_body"]
        self.assertNotIn("<a href", body)
