"""The help ticket panel is checked once a minute: each check is two API
requests, and the panel changes only when staff edit a category."""

import unittest


class TicketPanelLoopTestCase(unittest.TestCase):
    def test_the_panel_is_checked_once_a_minute(self):
        # pylint: disable-next=import-outside-toplevel
        from app.client import sync_help_ticket_panel

        self.assertEqual(
            sync_help_ticket_panel.hours * 3600
            + sync_help_ticket_panel.minutes * 60
            + sync_help_ticket_panel.seconds,
            60,
        )
