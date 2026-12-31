"""
The backend posts Discord buttons that the bot (a separate deployable in
bot/) handles. Both sides must agree on the custom_ids, and posted messages
keep theirs forever. bot/app/custom_ids.py is the bot's definition; this test
loads it by path and checks every id the backend builds against it.
"""

import importlib.util
import os
import re
from functools import partial
from pathlib import Path
from unittest import skipUnless

from django.test import SimpleTestCase

from agent_access.help_ticket_tools import (
    CLOSE_CUSTOM_ID_PREFIX as HELP_TICKET_CLOSE_PREFIX,
)
from agent_access.help_ticket_tools import (
    CLOSE_REASON_CUSTOM_ID_PREFIX as HELP_TICKET_CLOSE_REASON_PREFIX,
)
from agent_access.help_ticket_tools import (
    close_custom_id as help_ticket_close_custom_id,
)
from agent_access.help_ticket_tools import (
    close_reason_custom_id as help_ticket_close_reason_custom_id,
)
from applications.associate_tickets import (
    accept_custom_id as associate_accept_custom_id,
)
from applications.associate_tickets import (
    missing_custom_id as associate_missing_custom_id,
)
from buyback.helpers.purchase_discord_buttons import (
    CANCEL_CUSTOM_ID_PREFIX,
    CLOSE_CUSTOM_ID_PREFIX,
    COMPLETE_CUSTOM_ID_PREFIX,
    CONTRACT_ACCEPTED_CUSTOM_ID_PREFIX,
    CONTRACT_UP_CUSTOM_ID_PREFIX,
    cancel_custom_id,
    close_custom_id,
    complete_custom_id,
    contract_accepted_custom_id,
    contract_up_custom_id,
)
from fleets.helpers.invite_feedback_discord import (
    ANSWER_CUSTOM_ID_PREFIX as FEEDBACK_ANSWER_PREFIX,
)
from fleets.helpers.invite_feedback_discord import (
    answer_custom_id as feedback_answer_custom_id,
)
from fleets.helpers.npsi_discord import (
    POST_CUSTOM_ID_PREFIX,
    PREPING_CUSTOM_ID_PREFIX,
    TRACK_CUSTOM_ID_PREFIX,
    post_custom_id,
    preping_custom_id,
    track_custom_id,
)
from fleets.helpers.private_fleet_discord import (
    AVAILABLE_CUSTOM_ID_PREFIX,
    SIT_OUT_CUSTOM_ID_PREFIX,
    STOP_INVITES_CUSTOM_ID_PREFIX,
    available_custom_id,
    sit_out_custom_id,
    stop_invites_custom_id,
)
from fleets.helpers.scouting_message import (
    MENU_CUSTOM_ID_PREFIX,
    TAKE_CUSTOM_ID_PREFIX,
    menu_custom_id,
    take_custom_id,
)
from fleets.notifications import (
    FLEET_COMING_CUSTOM_ID_PREFIX,
    fleet_coming_custom_id,
)
from industry.helpers.lp_purchase_discord import (
    custom_id as lp_purchase_custom_id,
)
from industry.helpers.lp_buyback_discord_buttons import (
    ISK_SENT_CUSTOM_ID_PREFIX,
    LP_SENT_CUSTOM_ID_PREFIX,
    isk_sent_custom_id,
    lp_sent_custom_id,
)
from learning.mentors.discord import (
    CANCEL_CUSTOM_ID_PREFIX as MENTOR_CANCEL_PREFIX,
)
from learning.mentors.discord import (
    CLOSE_CUSTOM_ID_PREFIXES as MENTOR_CLOSE_PREFIXES,
)
from learning.mentors.discord import (
    CONFIRM_CUSTOM_ID_PREFIX as MENTOR_CONFIRM_PREFIX,
)
from learning.mentors.discord import (
    PASS_CUSTOM_ID_PREFIX as MENTOR_PASS_PREFIX,
)
from learning.mentors.discord import (
    RATE_CUSTOM_ID_PREFIXES as MENTOR_RATE_PREFIXES,
)
from learning.mentors.discord import (
    cancel_custom_id as mentor_cancel_custom_id,
)
from learning.mentors.discord import close_custom_id as mentor_close_custom_id
from learning.mentors.discord import (
    confirm_custom_id as mentor_confirm_custom_id,
)
from learning.mentors.discord import pass_custom_id as mentor_pass_custom_id
from learning.mentors.discord import rate_custom_id as mentor_rate_custom_id
from notifications.discord_buttons import (
    NOTIF_ACK_CUSTOM_ID_PREFIX,
    NOTIF_FORM_CUSTOM_ID_PREFIX,
    NOTIF_HELPFUL_CUSTOM_ID_PREFIX,
    NOTIF_NO_CUSTOM_ID_PREFIX,
    NOTIF_YES_CUSTOM_ID_PREFIX,
    ack_custom_id,
    form_custom_id,
    helpful_custom_id,
    no_custom_id,
    yes_custom_id,
)
from tribes.helpers.chief_discord import (
    APPOINT_CUSTOM_ID_PREFIX as CHIEF_APPOINT_PREFIX,
)
from tribes.helpers.chief_discord import (
    DECLINE_CUSTOM_ID_PREFIX as CHIEF_DECLINE_PREFIX,
)
from tribes.helpers.chief_discord import (
    appoint_custom_id as chief_appoint_custom_id,
)
from tribes.helpers.chief_discord import (
    decline_custom_id as chief_decline_custom_id,
)
from tribes.helpers.invitation_discord import (
    DECLINE_CUSTOM_ID_PREFIX,
    decline_custom_id,
)

BOT_CUSTOM_IDS = (
    Path(__file__).resolve().parents[2] / "bot" / "app" / "custom_ids.py"
)


def _load_bot_custom_ids():
    spec = importlib.util.spec_from_file_location(
        "bot_custom_ids", BOT_CUSTOM_IDS
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BotCustomIdsPresentTestCase(SimpleTestCase):
    def test_bot_definition_is_checked_out_in_ci(self):
        # The backend image ships without bot/, so the parity test skips
        # there; in CI (a full checkout) it must run.
        if os.environ.get("CI"):
            self.assertTrue(BOT_CUSTOM_IDS.exists(), BOT_CUSTOM_IDS)


@skipUnless(BOT_CUSTOM_IDS.exists(), "bot/ is not checked out")
class BotCustomIdParityTestCase(SimpleTestCase):
    def setUp(self):
        self.bot = _load_bot_custom_ids()

    def test_prefixes_match(self):
        pairs = [
            (COMPLETE_CUSTOM_ID_PREFIX, self.bot.BUYBACK_COMPLETE_PREFIX),
            (CANCEL_CUSTOM_ID_PREFIX, self.bot.BUYBACK_CANCEL_PREFIX),
            (
                CONTRACT_UP_CUSTOM_ID_PREFIX,
                self.bot.BUYBACK_CONTRACT_UP_PREFIX,
            ),
            (
                CONTRACT_ACCEPTED_CUSTOM_ID_PREFIX,
                self.bot.BUYBACK_CONTRACT_ACCEPTED_PREFIX,
            ),
            (CLOSE_CUSTOM_ID_PREFIX, self.bot.BUYBACK_CLOSE_PREFIX),
            (LP_SENT_CUSTOM_ID_PREFIX, self.bot.LP_BUYBACK_LP_SENT_PREFIX),
            (ISK_SENT_CUSTOM_ID_PREFIX, self.bot.LP_BUYBACK_ISK_SENT_PREFIX),
            (NOTIF_ACK_CUSTOM_ID_PREFIX, self.bot.NOTIF_ACK_PREFIX),
            (NOTIF_HELPFUL_CUSTOM_ID_PREFIX, self.bot.NOTIF_HELPFUL_PREFIX),
            (NOTIF_YES_CUSTOM_ID_PREFIX, self.bot.NOTIF_YES_PREFIX),
            (NOTIF_NO_CUSTOM_ID_PREFIX, self.bot.NOTIF_NO_PREFIX),
            (NOTIF_FORM_CUSTOM_ID_PREFIX, self.bot.NOTIF_FORM_PREFIX),
            (POST_CUSTOM_ID_PREFIX, self.bot.NPSI_POST_PREFIX),
            (PREPING_CUSTOM_ID_PREFIX, self.bot.NPSI_PREPING_PREFIX),
            (TRACK_CUSTOM_ID_PREFIX, self.bot.NPSI_TRACK_PREFIX),
            (DECLINE_CUSTOM_ID_PREFIX, self.bot.TRIBE_INVITE_DECLINE_PREFIX),
            (CHIEF_APPOINT_PREFIX, self.bot.TRIBE_CHIEF_APPOINT_PREFIX),
            (CHIEF_DECLINE_PREFIX, self.bot.TRIBE_CHIEF_DECLINE_PREFIX),
            (AVAILABLE_CUSTOM_ID_PREFIX, self.bot.FLEET_INVITE_IN_PREFIX),
            (SIT_OUT_CUSTOM_ID_PREFIX, self.bot.FLEET_INVITE_OUT_PREFIX),
            (
                STOP_INVITES_CUSTOM_ID_PREFIX,
                self.bot.FLEET_INVITE_STOP_PREFIX,
            ),
            (FLEET_COMING_CUSTOM_ID_PREFIX, self.bot.FLEET_COMING_PREFIX),
            (TAKE_CUSTOM_ID_PREFIX, self.bot.FLEET_SCOUT_TAKE_PREFIX),
            (MENU_CUSTOM_ID_PREFIX, self.bot.FLEET_SCOUT_MENU_PREFIX),
            (FEEDBACK_ANSWER_PREFIX, self.bot.INVITE_FEEDBACK_ANSWER_PREFIX),
            (MENTOR_PASS_PREFIX, self.bot.MENTOR_PASS_PREFIX),
            (HELP_TICKET_CLOSE_PREFIX, self.bot.HELP_TICKET_CLOSE_PREFIX),
            (
                HELP_TICKET_CLOSE_REASON_PREFIX,
                self.bot.HELP_TICKET_CLOSE_REASON_PREFIX,
            ),
            (MENTOR_CANCEL_PREFIX, self.bot.MENTOR_CANCEL_PREFIX),
            (MENTOR_CONFIRM_PREFIX, self.bot.MENTOR_CONFIRM_PREFIX),
        ]
        for backend, bot in pairs:
            self.assertEqual(backend, bot)
        self.assertEqual(MENTOR_RATE_PREFIXES, self.bot.MENTOR_RATE_PREFIXES)
        self.assertEqual(MENTOR_CLOSE_PREFIXES, self.bot.MENTOR_CLOSE_PREFIXES)

    def test_every_backend_id_matches_a_bot_template(self):
        pairs = [
            (complete_custom_id, self.bot.BUYBACK_COMPLETE_TEMPLATE),
            (cancel_custom_id, self.bot.BUYBACK_CANCEL_TEMPLATE),
            (contract_up_custom_id, self.bot.BUYBACK_CONTRACT_UP_TEMPLATE),
            (
                contract_accepted_custom_id,
                self.bot.BUYBACK_CONTRACT_ACCEPTED_TEMPLATE,
            ),
            (close_custom_id, self.bot.BUYBACK_CLOSE_TEMPLATE),
            (lp_sent_custom_id, self.bot.LP_BUYBACK_LP_SENT_TEMPLATE),
            (isk_sent_custom_id, self.bot.LP_BUYBACK_ISK_SENT_TEMPLATE),
            (ack_custom_id, self.bot.NOTIF_ACK_TEMPLATE),
            (helpful_custom_id, self.bot.NOTIF_HELPFUL_TEMPLATE),
            (yes_custom_id, self.bot.NOTIF_YES_TEMPLATE),
            (no_custom_id, self.bot.NOTIF_NO_TEMPLATE),
            (form_custom_id, self.bot.NOTIF_FORM_TEMPLATE),
            (post_custom_id, self.bot.NPSI_POST_TEMPLATE),
            (preping_custom_id, self.bot.NPSI_PREPING_TEMPLATE),
            (track_custom_id, self.bot.NPSI_TRACK_TEMPLATE),
            (decline_custom_id, self.bot.TRIBE_INVITE_DECLINE_TEMPLATE),
            (help_ticket_close_custom_id, self.bot.HELP_TICKET_CLOSE_TEMPLATE),
            (
                help_ticket_close_reason_custom_id,
                self.bot.HELP_TICKET_CLOSE_REASON_TEMPLATE,
            ),
            (associate_accept_custom_id, self.bot.ASSOCIATE_ACCEPT_TEMPLATE),
            (associate_missing_custom_id, self.bot.ASSOCIATE_MISSING_TEMPLATE),
            (
                partial(lp_purchase_custom_id, "take"),
                self.bot.LP_PURCHASE_TAKE_TEMPLATE,
            ),
            (
                partial(lp_purchase_custom_id, "cant_fill"),
                self.bot.LP_PURCHASE_CANT_FILL_TEMPLATE,
            ),
            (
                partial(lp_purchase_custom_id, "isk_received"),
                self.bot.LP_PURCHASE_ISK_TEMPLATE,
            ),
            (
                partial(lp_purchase_custom_id, "sent"),
                self.bot.LP_PURCHASE_SENT_TEMPLATE,
            ),
            (chief_appoint_custom_id, self.bot.TRIBE_CHIEF_APPOINT_TEMPLATE),
            (chief_decline_custom_id, self.bot.TRIBE_CHIEF_DECLINE_TEMPLATE),
            (available_custom_id, self.bot.FLEET_INVITE_IN_TEMPLATE),
            (sit_out_custom_id, self.bot.FLEET_INVITE_OUT_TEMPLATE),
            (fleet_coming_custom_id, self.bot.FLEET_COMING_TEMPLATE),
            (take_custom_id, self.bot.FLEET_SCOUT_TAKE_TEMPLATE),
            (menu_custom_id, self.bot.FLEET_SCOUT_MENU_TEMPLATE),
            (stop_invites_custom_id, self.bot.FLEET_INVITE_STOP_TEMPLATE),
            (
                feedback_answer_custom_id,
                self.bot.INVITE_FEEDBACK_ANSWER_TEMPLATE,
            ),
            (mentor_pass_custom_id, self.bot.MENTOR_PASS_TEMPLATE),
            (mentor_cancel_custom_id, self.bot.MENTOR_CANCEL_TEMPLATE),
            (mentor_confirm_custom_id, self.bot.MENTOR_CONFIRM_TEMPLATE),
        ]
        for answer, template in self.bot.MENTOR_RATE_TEMPLATES.items():
            pairs.append(
                (lambda n, a=answer: mentor_rate_custom_id(a, n), template)
            )
        for answer, template in self.bot.MENTOR_CLOSE_TEMPLATES.items():
            pairs.append(
                (lambda n, a=answer: mentor_close_custom_id(a, n), template)
            )
        for build, template in pairs:
            built = build(1234567890123)
            match = re.fullmatch(template, built)
            self.assertIsNotNone(match, f"{built!r} vs {template!r}")
            self.assertEqual("1234567890123", match.groups()[0])
