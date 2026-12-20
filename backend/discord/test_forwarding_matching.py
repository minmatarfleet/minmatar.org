"""Which fleets a registered channel may receive (issue #3556, tables A-D).

The rules are pure: no database, no Discord.
"""

from dataclasses import replace
from datetime import timedelta

from django.test import SimpleTestCase
from django.utils import timezone

from discord.forwarding.matching import (
    Event,
    FleetFacts,
    Owner,
    Registration,
    lists,
    pings,
    rule_problem,
)

NOW = timezone.now()
CAMPAIGN = 7
GROUP = 3
CORP = 98000001

# The columns of table A.
ALLIANCE = Registration(owner=Owner.ALLIANCE)
ALLY_CORP = Registration(
    owner=Owner.CORPORATION, corporation_id=CORP, in_alliance=True
)
FOLLOWER = Registration(
    owner=Owner.CORPORATION,
    corporation_id=CORP,
    in_alliance=False,
    followed_group_ids=frozenset({GROUP}),
)
COORDINATION = Registration(
    owner=Owner.CAMPAIGN_COORDINATION, campaign_id=CAMPAIGN
)
ALLY = Registration(owner=Owner.CAMPAIGN_ALLY, campaign_id=CAMPAIGN)
COLUMNS = (ALLIANCE, ALLY_CORP, FOLLOWER, COORDINATION, ALLY)

ALLIANCE_FLEET = FleetFacts(
    start_time=NOW + timedelta(hours=2),
    status="pending",
    has_audience=True,
    audience_on_schedule=True,
    audience_open_to_alliance=True,
)
IN_CAMPAIGN = replace(
    ALLIANCE_FLEET,
    campaign_id=CAMPAIGN,
    campaign_status="active",
    coordinator_may_fleets=True,
)
# An allied fleet reads like any campaign fleet once it has an audience.
ALLIED_WITH_AUDIENCE = IN_CAMPAIGN
ALLIED_NO_AUDIENCE = replace(
    ALLIED_WITH_AUDIENCE,
    has_audience=False,
    audience_on_schedule=False,
    audience_open_to_alliance=False,
    listed_without_audience=True,
)
TRIBE_FLEET = replace(
    ALLIANCE_FLEET,
    has_audience=False,
    audience_on_schedule=False,
    audience_open_to_alliance=False,
    host_group_id=GROUP,
    open_to_alliance=True,
    on_schedule=True,
)


def row(marks):
    """ "yyn--" -> a bool per column of COLUMNS."""
    return [mark == "y" for mark in marks]


TABLE_A = {
    "alliance fleet on the schedule": (ALLIANCE_FLEET, "yynnn"),
    "alliance fleet off the schedule": (
        replace(ALLIANCE_FLEET, audience_on_schedule=False),
        "nnnnn",
    ),
    "campaign fleet on the schedule": (IN_CAMPAIGN, "yynyy"),
    "campaign fleet off the schedule": (
        replace(IN_CAMPAIGN, audience_on_schedule=False),
        "nnnyy",
    ),
    "allied fleet with an audience": (ALLIED_WITH_AUDIENCE, "yynyy"),
    "allied fleet, campaign channels only": (ALLIED_NO_AUDIENCE, "yynyy"),
    "tribe fleet, open and scheduled": (TRIBE_FLEET, "yyynn"),
    "tribe fleet, not scheduled": (
        replace(TRIBE_FLEET, on_schedule=False),
        "nnnnn",
    ),
    "tribe fleet, members only": (
        replace(TRIBE_FLEET, open_to_alliance=False),
        "nnnnn",
    ),
    "members-only tribe fleet in a campaign": (
        replace(
            TRIBE_FLEET,
            open_to_alliance=False,
            campaign_id=CAMPAIGN,
            campaign_status="active",
            coordinator_may_fleets=True,
        ),
        "nnnnn",
    ),
    "private fleet": (replace(IN_CAMPAIGN, invite_only=True), "nnnnn"),
    "standing fleet": (replace(IN_CAMPAIGN, kind="standing"), "nnnnn"),
    "gang": (replace(IN_CAMPAIGN, kind="gang"), "nnnnn"),
    "cancelled": (replace(IN_CAMPAIGN, status="cancelled"), "nnnnn"),
    "complete": (replace(IN_CAMPAIGN, status="complete"), "nnnnn"),
    "forming now": (
        replace(
            IN_CAMPAIGN, status="active", start_time=NOW - timedelta(hours=1)
        ),
        "yynyy",
    ),
    "start passed, not started": (
        replace(IN_CAMPAIGN, start_time=NOW - timedelta(seconds=1)),
        "nnnnn",
    ),
    "draft campaign": (
        replace(IN_CAMPAIGN, campaign_status="draft"),
        "yynyn",
    ),
    "completed campaign": (
        replace(IN_CAMPAIGN, campaign_status="completed"),
        "yynnn",
    ),
    "cancelled campaign": (
        replace(IN_CAMPAIGN, campaign_status="cancelled"),
        "yynnn",
    ),
    "undisclosed, ally may not see": (
        replace(IN_CAMPAIGN, coordinator_may_fleets=False),
        "yynyn",
    ),
}


class ScheduleListingTest(SimpleTestCase):
    def test_every_cell_of_table_a(self):
        for name, (fleet, marks) in TABLE_A.items():
            for registration, expected in zip(COLUMNS, row(marks)):
                with self.subTest(fleet=name, owner=registration):
                    self.assertEqual(lists(registration, fleet, NOW), expected)


class PingTest(SimpleTestCase):
    """Table B for stored registrations. Audience, tribe group and follow
    channels keep their own senders."""

    def test_who_is_pinged(self):
        cases = {
            "alliance fleet": (ALLIANCE_FLEET, "yynnn"),
            "audience off the schedule": (
                replace(ALLIANCE_FLEET, audience_on_schedule=False),
                "yynnn",
            ),
            "campaign fleet": (IN_CAMPAIGN, "yynyy"),
            "allied fleet, campaign channels only": (
                ALLIED_NO_AUDIENCE,
                "nnnyy",
            ),
            "tribe fleet, open": (
                replace(TRIBE_FLEET, on_schedule=False),
                "nnynn",
            ),
            "tribe fleet, members only": (
                replace(TRIBE_FLEET, open_to_alliance=False),
                "nnnnn",
            ),
            "private": (replace(IN_CAMPAIGN, invite_only=True), "nnnnn"),
            "gang": (replace(IN_CAMPAIGN, kind="gang"), "nnnnn"),
            "cancelled": (replace(IN_CAMPAIGN, status="cancelled"), "nnnnn"),
            "draft campaign": (
                replace(IN_CAMPAIGN, campaign_status="draft"),
                "yynyn",
            ),
        }
        for name, (fleet, marks) in cases.items():
            for registration, expected in zip(COLUMNS, row(marks)):
                with self.subTest(fleet=name, owner=registration):
                    self.assertEqual(pings(registration, fleet), expected)

    def test_an_alliance_corporation_is_pinged_for_a_followed_group(self):
        following = replace(ALLY_CORP, followed_group_ids=frozenset({GROUP}))
        self.assertTrue(pings(following, TRIBE_FLEET))

    def test_a_restricted_audience_pings_no_registered_channel(self):
        restricted = replace(ALLIANCE_FLEET, audience_open_to_alliance=False)
        self.assertFalse(pings(ALLIANCE, restricted))
        self.assertFalse(pings(ALLY_CORP, restricted))
        # The alliance #schedule lists it today, so it stays listed.
        self.assertTrue(lists(ALLIANCE, restricted, NOW))


class FilterTest(SimpleTestCase):
    """Table C: filters only narrow."""

    def test_campaign_filter(self):
        only = replace(ALLIANCE, only_campaign_id=CAMPAIGN)
        self.assertTrue(lists(only, IN_CAMPAIGN, NOW))
        self.assertFalse(lists(only, ALLIANCE_FLEET, NOW))
        self.assertFalse(pings(only, ALLIANCE_FLEET))

    def test_tribe_group_filter(self):
        only = replace(ALLY_CORP, only_tribe_group_id=GROUP)
        self.assertTrue(lists(only, TRIBE_FLEET, NOW))
        self.assertFalse(lists(only, ALLIANCE_FLEET, NOW))

    def test_own_fleets_only(self):
        only = replace(ALLY_CORP, own_fleets_only=True)
        mine = replace(ALLIANCE_FLEET, fc_corporation_id=CORP)
        theirs = replace(ALLIANCE_FLEET, fc_corporation_id=CORP + 1)
        unknown = ALLIANCE_FLEET
        self.assertTrue(lists(only, mine, NOW))
        self.assertFalse(lists(only, theirs, NOW))
        self.assertFalse(lists(only, unknown, NOW))

    def test_own_fleets_only_without_a_corporation(self):
        only = replace(ALLIANCE, own_fleets_only=True)
        self.assertFalse(lists(only, ALLIANCE_FLEET, NOW))
        self.assertFalse(pings(only, ALLIANCE_FLEET))

    def test_a_filter_never_widens(self):
        only = replace(FOLLOWER, only_campaign_id=CAMPAIGN)
        self.assertFalse(lists(only, IN_CAMPAIGN, NOW))


class ClearanceChangeTest(SimpleTestCase):
    """Table D: clearance is read at send time."""

    def test_a_corporation_that_left_keeps_only_followed_groups(self):
        left = replace(
            ALLY_CORP,
            in_alliance=False,
            followed_group_ids=frozenset({GROUP}),
        )
        self.assertFalse(lists(left, ALLIANCE_FLEET, NOW))
        self.assertTrue(lists(left, TRIBE_FLEET, NOW))

    def test_an_ally_without_the_fleets_scope_gets_nothing(self):
        fleet = replace(IN_CAMPAIGN, coordinator_may_fleets=False)
        self.assertFalse(pings(ALLY, fleet))
        self.assertFalse(lists(ALLY, fleet, NOW))

    def test_another_campaigns_channels_get_nothing(self):
        other = replace(IN_CAMPAIGN, campaign_id=CAMPAIGN + 1)
        for registration in (COORDINATION, ALLY):
            self.assertFalse(lists(registration, other, NOW))
            self.assertFalse(pings(registration, other))


class RestrictedAudienceListingTest(SimpleTestCase):
    def test_a_corporation_channel_does_not_list_a_restricted_audience(self):
        restricted = replace(ALLIANCE_FLEET, audience_open_to_alliance=False)
        self.assertFalse(lists(ALLY_CORP, restricted, NOW))
        self.assertTrue(lists(ALLIANCE, restricted, NOW))


class RuleProblemTest(SimpleTestCase):
    def test_what_can_be_saved(self):
        corp = {"owner": Owner.CORPORATION, "corporation_id": 1}
        coordination = {"owner": Owner.CAMPAIGN_COORDINATION, "campaign_id": 7}
        ally = {"owner": Owner.CAMPAIGN_ALLY, "campaign_link_id": 2}
        alliance = {"owner": Owner.ALLIANCE}
        ping, board = Event.FLEET_PING, Event.FLEET_SCHEDULE
        cases = [
            # (allowed, event, fields)
            (True, board, alliance),
            (False, ping, alliance),  # "every alliance fleet"
            (True, ping, {**alliance, "audience_id": 5}),
            (True, ping, {**alliance, "campaign_id": 7}),
            (False, ping, {**alliance, "tribe_group_id": 3}),
            (False, Event.TIMERBOARD, alliance),
            (True, Event.TIMERBOARD, {**alliance, "campaign_id": 7}),
            (True, ping, corp),
            (False, ping, {"owner": Owner.CORPORATION}),
            (False, ping, {**corp, "audience_id": 5}),
            (False, Event.TIMERBOARD, corp),
            (False, Event.TIMER_INTEL, corp),
            (False, Event.TIMER_INTEL, {**alliance, "campaign_id": 7}),
            (True, Event.STRUCTURE_INTEL, coordination),
            (False, ping, {"owner": Owner.CAMPAIGN_COORDINATION}),
            (True, ping, ally),
            (False, ping, {"owner": Owner.CAMPAIGN_ALLY}),
            (False, ping, {**ally, "campaign_id": 7}),
            (False, ping, {**alliance, "audience_id": 5, "corporation_id": 1}),
            (False, board, {**alliance, "own_fleets_only": True}),
            (False, "no_such_event", alliance),
            (False, ping, {"owner": "no_such_owner"}),
        ]
        for allowed, event, fields in cases:
            with self.subTest(event=event, **fields):
                problem = rule_problem(event=event, **fields)
                self.assertEqual(problem is None, allowed, problem)
