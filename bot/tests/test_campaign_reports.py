"""/campaign-timer and /campaign-structure send what the modal holds."""

import threading
import unittest
from unittest.mock import AsyncMock, MagicMock, patch


def _interaction():
    interaction = MagicMock()
    interaction.guild_id = 555
    interaction.user.id = 9001
    interaction.response.send_message = AsyncMock()
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


def _pick(select, value):
    select._values = [value]  # what Discord sends back on submit


def _labels(modal):
    return [item.text for item in modal.children]


class CampaignReportTestCase(unittest.IsolatedAsyncioTestCase):
    def test_forms_follow_the_website(self):
        # pylint: disable=import-outside-toplevel
        from app.campaign_reports.views import (
            StructureReportModal,
            TimerReportModal,
        )

        self.assertEqual(
            _labels(TimerReportModal()),
            [
                "Type",
                "State",
                "Selected Item, copied",
                "Owning corporation",
            ],
        )
        structure = StructureReportModal()
        self.assertEqual(
            _labels(structure),
            [
                "Type",
                "Selected Item, copied",
                "Owning corporation",
                "Fitting",
                "Reinforcement hour",
            ],
        )
        # Discord allows five fields and 25 options per dropdown.
        self.assertEqual(len(structure.reinforce_hour.options), 25)
        self.assertLessEqual(len(structure.structure_type.options), 25)

    async def test_timer_report_posts_off_the_event_loop(self):
        # pylint: disable=import-outside-toplevel
        from app.campaign_reports.api import ReportResult
        from app.campaign_reports.views import TimerReportModal

        loop_thread = threading.current_thread()
        seen = {}

        def fake_submit(request):
            seen["thread"] = threading.current_thread()
            seen["request"] = request
            return ReportResult(
                message="Timer added.", campaign="Push", url="https://x/t"
            )

        modal = TimerReportModal("")
        _pick(modal.structure_type, "fortizar")
        _pick(modal.state, "armor")
        modal.paste._value = "Kamela - Fort\n0 m\nReinforced until 2026.11.23"
        modal.corporation_name._value = " Bad Guys "
        interaction = _interaction()

        with patch(
            "app.campaign_reports.views.submit_report", side_effect=fake_submit
        ):
            await modal.on_submit(interaction)

        self.assertIsNot(loop_thread, seen["thread"])
        request = seen["request"]
        self.assertEqual(request.kind, "timer")
        self.assertEqual(request.guild_id, 555)
        self.assertEqual(request.discord_user_id, 9001)
        self.assertEqual(request.structure_type, "fortizar")
        self.assertEqual(request.timer_state, "armor")
        self.assertEqual(request.corporation_name, "Bad Guys")
        interaction.followup.send.assert_awaited_once_with(
            "Timer added.\nhttps://x/t", ephemeral=True
        )

    async def test_structure_report_sends_fitting_and_hour(self):
        # pylint: disable=import-outside-toplevel
        from app.campaign_reports.api import ReportError
        from app.campaign_reports.views import StructureReportModal

        modal = StructureReportModal("push")
        _pick(modal.structure_type, "astrahus")
        _pick(modal.reinforce_hour, "19")
        modal.paste._value = "Kamela - Astra"
        modal.corporation_name._value = ""
        modal.fitting._value = "Standup Market Hub I\n"
        interaction = _interaction()

        with patch(
            "app.campaign_reports.views.submit_report",
            side_effect=ReportError("Only the campaign's Recon"),
        ) as submit:
            await modal.on_submit(interaction)

        request = submit.call_args.args[0]
        self.assertEqual(request.campaign, "push")
        self.assertEqual(request.structure_type, "astrahus")
        self.assertEqual(request.reinforce_hour, 19)
        self.assertEqual(request.fitting, "Standup Market Hub I")
        interaction.followup.send.assert_awaited_once_with(
            "Only the campaign's Recon", ephemeral=True
        )

    async def test_hour_not_known_sends_none(self):
        # pylint: disable=import-outside-toplevel
        from app.campaign_reports.api import ReportResult
        from app.campaign_reports.views import NOT_KNOWN, StructureReportModal

        modal = StructureReportModal()
        _pick(modal.structure_type, "astrahus")
        _pick(modal.reinforce_hour, NOT_KNOWN)
        modal.paste._value = "Kamela - Astra"
        modal.corporation_name._value = ""
        modal.fitting._value = ""
        interaction = _interaction()

        with patch(
            "app.campaign_reports.views.submit_report",
            return_value=ReportResult(message="ok", campaign="P", url="u"),
        ) as submit:
            await modal.on_submit(interaction)

        self.assertIsNone(submit.call_args.args[0].reinforce_hour)


if __name__ == "__main__":
    unittest.main()
