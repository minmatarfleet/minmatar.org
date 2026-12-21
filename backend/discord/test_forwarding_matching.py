"""What a forwarding rule may be and which fleets it gets (issue #3556, tables A-D).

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
    Rule,
    lists,
    pings,
    rule_problem,
)

NOW = timezone.now()
CAMPAIGN = 7
GROUP = 3
AUDIENCE = 5
CORP = 98000001

# The columns of table A.
ALLIANCE = Rule(owner=Owner.ALLIANCE)
ALLY_CORP = Rule(
    owner=Owner.CORPORATION, corporation_id=CORP, in_alliance=True
)
FOLLOWER = Rule(
    owner=Owner.CORPORATION,
    corporation_id=CORP,
    in_alliance=False,
    followed_group_ids=frozenset({GROUP}),
)
COORDINATION = Rule(owner=Owner.CAMPAIGN_COORDINATION, campaign_id=CAMPAIGN)
ALLY = Rule(owner=Owner.CAMPAIGN_ALLY, campaign_id=CAMPAIGN)
ALLIANCE_PING = replace(ALLIANCE, audience_id=AUDIENCE)
COLUMNS = (ALLIANCE, ALLY_CORP, FOLLOWER, COORDINATION, ALLY)

ALLIANCE_FLEET = FleetFacts(
    start_time=NOW + timedelta(hours=2),
    status="pending",
    audience_id=AUDIENCE,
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
    audience_id=None,
    audience_on_schedule=False,
    audience_open_to_alliance=False,
    listed_without_audience=True,
)
TRIBE_FLEET = replace(
    ALLIANCE_FLEET,
    audience_id=None,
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
    "archived campaign": (
        replace(IN_CAMPAIGN, campaign_status="archived"),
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
            for rule, expected in zip(COLUMNS, row(marks)):
                with self.subTest(fleet=name, owner=rule):
                    self.assertEqual(lists(rule, fleet, NOW), expected)


class PingTest(SimpleTestCase):
    """Table B."""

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
            # Never on the schedule, but they ping when they start.
            "standing": (replace(IN_CAMPAIGN, kind="standing"), "yynyy"),
            "gang": (replace(IN_CAMPAIGN, kind="gang"), "yynyy"),
            "private gang": (
                replace(IN_CAMPAIGN, kind="gang", invite_only=True),
                "nnnnn",
            ),
            "cancelled": (replace(IN_CAMPAIGN, status="cancelled"), "nnnnn"),
            "draft campaign": (
                replace(IN_CAMPAIGN, campaign_status="draft"),
                "yynyn",
            ),
        }
        columns = (ALLIANCE_PING, *COLUMNS[1:])
        for name, (fleet, marks) in cases.items():
            for rule, expected in zip(columns, row(marks)):
                with self.subTest(fleet=name, owner=rule):
                    self.assertEqual(pings(rule, fleet), expected)

    def test_an_alliance_corporation_is_pinged_for_a_followed_group(self):
        following = replace(ALLY_CORP, followed_group_ids=frozenset({GROUP}))
        self.assertTrue(pings(following, TRIBE_FLEET))

    def test_a_restricted_audience_pings_no_registered_channel(self):
        restricted = replace(ALLIANCE_FLEET, audience_open_to_alliance=False)
        self.assertFalse(pings(ALLY_CORP, restricted))
        # The alliance #schedule lists it today, so it stays listed.
        self.assertTrue(lists(ALLIANCE, restricted, NOW))


class FilterTest(SimpleTestCase):
    """Table C: filters only narrow."""

    def test_campaign_filter(self):
        only = replace(ALLIANCE, campaign_id=CAMPAIGN)
        self.assertTrue(lists(only, IN_CAMPAIGN, NOW))
        self.assertFalse(lists(only, ALLIANCE_FLEET, NOW))
        self.assertFalse(pings(only, ALLIANCE_FLEET))

    def test_tribe_group_filter(self):
        only = replace(ALLY_CORP, tribe_group_id=GROUP)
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
        self.assertFalse(
            pings(replace(ALLIANCE_PING, own_fleets_only=True), ALLIANCE_FLEET)
        )

    def test_adding_a_filter_never_widens(self):
        """Every rule that names more gets no more, for every fleet here."""
        filters = {
            "campaign_id": CAMPAIGN,
            "audience_id": AUDIENCE,
            "tribe_group_id": GROUP,
            "own_fleets_only": True,
        }
        fleets = [fleet for fleet, _ in TABLE_A.values()]
        fleets += [CAPITALS_FLEET, CAPITALS_IN_WAR, TRIBE_IN_WAR]
        wider = {
            "lists": (ALLIANCE, ALLY_CORP, FOLLOWER),
            # An alliance ping rule names an audience or a campaign.
            "pings": (ALLIANCE_PING, WAR, ALLY_CORP, FOLLOWER),
        }
        checks = {"lists": lambda r, f: lists(r, f, NOW), "pings": pings}
        for check, rules in wider.items():
            for rule in rules:
                for name, value in filters.items():
                    narrower = replace(rule, **{name: value})
                    for fleet in fleets:
                        with self.subTest(check, rule=narrower, fleet=fleet):
                            if checks[check](narrower, fleet):
                                self.assertTrue(checks[check](rule, fleet))

    def test_a_corporation_gets_nothing_from_a_campaign_it_filters_on(self):
        only = replace(FOLLOWER, campaign_id=CAMPAIGN)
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
        for rule in (COORDINATION, ALLY):
            self.assertFalse(lists(rule, other, NOW))
            self.assertFalse(pings(rule, other))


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
            # A group's fleets ping its own channel, never an alliance rule.
            (
                False,
                ping,
                {**alliance, "campaign_id": 7, "tribe_group_id": 3},
            ),
            (True, board, {**alliance, "tribe_group_id": 3}),
            (True, Event.TIMERBOARD, alliance),  # every timer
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


WAR = replace(ALLIANCE, campaign_id=CAMPAIGN)
CAPITALS = replace(ALLIANCE, audience_id=AUDIENCE + 1)
CAPITALS_FLEET = replace(
    ALLIANCE_FLEET, audience_id=AUDIENCE + 1, audience_open_to_alliance=False
)
CAPITALS_IN_WAR = replace(
    IN_CAMPAIGN, audience_id=AUDIENCE + 1, audience_open_to_alliance=False
)
TRIBE_IN_WAR = replace(
    TRIBE_FLEET, campaign_id=CAMPAIGN, campaign_status="active"
)


class AlliancePingTest(SimpleTestCase):
    """An alliance rule pings for its audience or its campaign."""

    def test_who_pings_which_channel(self):
        # Columns: ALLIANCE_PING, CAPITALS, WAR.
        cases = {
            "alliance fleet": (ALLIANCE_FLEET, "ynn"),
            "capitals fleet": (CAPITALS_FLEET, "nyn"),
            "alliance fleet in the war": (IN_CAMPAIGN, "yny"),
            "capitals fleet in the war": (CAPITALS_IN_WAR, "nyn"),
            "allied fleet with an audience": (ALLIED_WITH_AUDIENCE, "yny"),
            "allied fleet, no audience": (ALLIED_NO_AUDIENCE, "nny"),
            "tribe fleet": (TRIBE_FLEET, "nnn"),
            "tribe fleet in the war": (TRIBE_IN_WAR, "nny"),
            "tribe fleet in the war, not on the schedule": (
                replace(TRIBE_IN_WAR, on_schedule=False),
                "nny",
            ),
            "members-only tribe fleet in the war": (
                replace(TRIBE_IN_WAR, open_to_alliance=False),
                "nnn",
            ),
            "tribe fleet in another war": (
                replace(TRIBE_IN_WAR, campaign_id=CAMPAIGN + 1),
                "nnn",
            ),
            "tribe fleet, war is over": (
                replace(TRIBE_IN_WAR, campaign_status="completed"),
                "nnn",
            ),
            "private": (replace(IN_CAMPAIGN, invite_only=True), "nnn"),
            "standing": (replace(IN_CAMPAIGN, kind="standing"), "yny"),
            "war is over": (
                replace(IN_CAMPAIGN, campaign_status="completed"),
                "ynn",
            ),
        }
        for name, (fleet, marks) in cases.items():
            for rule, expected in zip(
                (ALLIANCE_PING, CAPITALS, WAR), row(marks)
            ):
                with self.subTest(fleet=name, rule=rule):
                    self.assertEqual(pings(rule, fleet), expected)

    def test_an_unfiltered_alliance_rule_pings_nothing(self):
        self.assertFalse(pings(ALLIANCE, ALLIANCE_FLEET))

    def test_two_filters_must_both_match(self):
        both = replace(WAR, audience_id=AUDIENCE)
        self.assertTrue(pings(both, IN_CAMPAIGN))
        self.assertFalse(pings(both, ALLIANCE_FLEET))
        self.assertFalse(pings(both, CAPITALS_IN_WAR))
        self.assertFalse(pings(both, TRIBE_IN_WAR))
        for status in ("draft", "completed", "archived"):
            over = replace(IN_CAMPAIGN, campaign_status=status)
            with self.subTest(status=status):
                self.assertFalse(pings(both, over))

    def test_a_campaign_schedule_shows_what_the_alliance_may_see(self):
        self.assertTrue(lists(WAR, IN_CAMPAIGN, NOW))
        self.assertTrue(lists(WAR, ALLIED_NO_AUDIENCE, NOW))
        self.assertFalse(lists(WAR, CAPITALS_IN_WAR, NOW))
        for status in ("draft", "completed", "archived"):
            over = replace(IN_CAMPAIGN, campaign_status=status)
            with self.subTest(status=status):
                self.assertFalse(lists(WAR, over, NOW))


class MalformedRuleTest(SimpleTestCase):
    def test_a_campaign_owner_without_a_campaign_gets_nothing(self):
        for owner in (Owner.CAMPAIGN_COORDINATION, Owner.CAMPAIGN_ALLY):
            for fleet in (ALLIANCE_FLEET, IN_CAMPAIGN):
                with self.subTest(owner=owner, campaign=fleet.campaign_id):
                    self.assertFalse(lists(Rule(owner=owner), fleet, NOW))
                    self.assertFalse(pings(Rule(owner=owner), fleet))

    def test_an_audience_filter_never_widens_a_corporation_rule(self):
        rule = replace(ALLY_CORP, audience_id=AUDIENCE + 1)
        self.assertFalse(lists(rule, CAPITALS_FLEET, NOW))
        self.assertFalse(pings(rule, CAPITALS_FLEET))
