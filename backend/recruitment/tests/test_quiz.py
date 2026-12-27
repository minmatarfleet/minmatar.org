"""The corporation quiz: the matching rule, its endpoints and link counts."""

from dataclasses import replace
from datetime import timedelta
from itertools import product
from unittest.mock import patch

from django.contrib.admin.sites import site
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import (
    Client,
    RequestFactory,
    SimpleTestCase,
    override_settings,
)
from django.utils import timezone

from app.test import TestCase
from applications.models import (
    CorporationRequirement,
    EveCorporationApplication,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from recruitment import quiz, quiz_corporations, quiz_times
from recruitment.link_results import link_results
from recruitment.models import QuizResult, ScoutOutreach, ScoutOutreachClick
from recruitment.quiz import Answers, Candidate, Need, match
from recruitment.scout_links import outreach_stats

SECRET = "frontend-secret"
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/141.0"


def _candidate(name, **values) -> Candidate:
    values.setdefault("corporation_id", sum(name.encode()))
    values.setdefault("regions", ["US"])
    return Candidate(name=name, **values)


ACADEMY = _candidate(
    "Minmatar Fleet Academy",
    academy=True,
    pilots=68,
    kill_shares={quiz.SMALL_GANGS: 42, quiz.BIG_FLEETS: 51},
    regions=["EU", "US", "AU"],
)
SOLTECH = _candidate(
    "Soltech Armada",
    pilots=108,
    kill_shares={quiz.SMALL_GANGS: 51, quiz.BIG_FLEETS: 33},
    activity_pilots={quiz.MINING: 13},
    regions=["US", "EU"],
    region_pilots={"US": 63, "EU": 60},
)
RATTINI = _candidate(
    "Rattini Tribe",
    pilots=161,
    kill_shares={quiz.SMALL_GANGS: 41, quiz.BIG_FLEETS: 52},
    activity_pilots={quiz.MINING: 37, quiz.CAPITALS: 56},
    regions=["EU", "US", "AU"],
    region_pilots={"US": 90, "EU": 128, "AU": 23},
    need=Need(quiz.NEED_SKILL_POINTS, 50_000_000),
)
SOLARIS = _candidate(
    "Solaris Expeditionary Corps",
    pilots=23,
    kill_shares={quiz.SMALL_GANGS: 23, quiz.BIG_FLEETS: 71},
    region_pilots={"US": 23},
)
DARK_TRIBE = _candidate(
    "The Dark Tribe",
    pilots=21,
    kill_shares={quiz.SMALL_GANGS: 48, quiz.BIG_FLEETS: 40},
    region_pilots={"US": 15},
    need=Need(quiz.NEED_KILLS),
)
EXTRACTION = _candidate(
    "Minmatar Extraction Company",
    mines=True,
    pilots=70,
    kill_shares={quiz.SMALL_GANGS: 30, quiz.BIG_FLEETS: 26},
    activity_pilots={quiz.MINING: 32},
    regions=["EU", "US"],
    region_pilots={"EU": 30, "US": 20},
)
ALL = [ACADEMY, SOLTECH, RATTINI, SOLARIS, DARK_TRIBE, EXTRACTION]


# Evenings in New York, Berlin and Sydney, in minutes ahead of EVE time.
OFFSETS = {"US": -300, "EU": 60, "AU": 600}


def _answers(activity, region, experience, size, characters=None):
    """Answers of a pilot who plays in that region's evenings."""
    return Answers(
        activity,
        ("weekday_evenings",),
        experience,
        size,
        characters,
        OFFSETS[region],
    )


def _match(activity, region, experience, size, candidates=None):
    return match(
        ALL if candidates is None else candidates,
        _answers(activity, region, experience, size),
    )


def _others(result):
    return [(other.candidate.name, other.reason) for other in result.others]


class MatchingRuleTestCase(SimpleTestCase):
    """The three results on the approved design."""

    def test_new_to_pvp(self):
        result = _match("small_gangs", "US", "new_to_pvp", "small")
        self.assertEqual("Soltech Armada", result.best.name)
        self.assertTrue(result.fits)
        self.assertFalse(result.best.fits_size("small"))
        self.assertEqual(
            [
                ("Solaris Expeditionary Corps", "when"),
                ("The Dark Tribe", "need"),
            ],
            _others(result),
        )

    def test_new_to_eve_is_the_academy_then_where_to_go_next(self):
        result = _match("big_fleets", "EU", "new_to_eve", "big")
        self.assertEqual("Minmatar Fleet Academy", result.best.name)
        self.assertEqual(
            [
                ("Soltech Armada", "after_academy"),
                ("Rattini Tribe", "need"),
            ],
            _others(result),
        )
        for activity, region, size in product(
            (*quiz.PVP_ACTIVITIES, "everything"),
            ("US", "AU"),
            ("small", "either"),
        ):
            self.assertIs(
                ACADEMY,
                _match(activity, region, "new_to_eve", size).best,
            )

    def test_new_to_eve_and_mining_is_a_mining_corporation(self):
        for region, size in product(("US", "EU", "AU"), ("small", "big")):
            result = _match("mining", region, "new_to_eve", size)
            self.assertIs(EXTRACTION, result.best)
            self.assertTrue(
                result.best.fits_experience(
                    _answers("mining", region, "new_to_eve", size)
                )
            )
            self.assertNotIn(EXTRACTION, [o.candidate for o in result.others])

    def test_a_new_miner_gets_the_academy_when_no_miners_take_them(self):
        strict = replace(EXTRACTION, need=Need(quiz.NEED_SHIPS))
        for candidates in (
            [ACADEMY, SOLTECH],
            [ACADEMY, SOLTECH, strict],
        ):
            result = _match("mining", "US", "new_to_eve", "either", candidates)
            self.assertIs(ACADEMY, result.best)

    def test_a_mining_corporation_is_never_a_pvp_answer(self):
        for answers in product(
            quiz.PVP_ACTIVITIES,
            ("US", "EU", "AU"),
            ("new_to_eve", "new_to_pvp", "experienced"),
            ("small", "big", "either"),
        ):
            result = _match(*answers)
            self.assertIsNot(EXTRACTION, result.best)
            self.assertNotIn(EXTRACTION, [o.candidate for o in result.others])
        self.assertIsNone(
            _match("capitals", "US", "experienced", "big", [EXTRACTION])
        )

    def test_size_decides_between_corporations_that_do_the_same(self):
        dark = replace(
            DARK_TRIBE, kill_shares={quiz.SMALL_GANGS: 39}, need=None
        )
        both = [SOLTECH, dark]
        for size, name in (
            ("small", "The Dark Tribe"),
            ("big", "Soltech Armada"),
            ("either", "Soltech Armada"),
        ):
            result = _match("small_gangs", "US", "experienced", size, both)
            self.assertEqual(name, result.best.name)

    def _bringing(self, characters, activity="big_fleets", size="big"):
        answers = _answers(activity, "US", "experienced", size, characters)
        return match(ALL, answers)

    def test_capitals_decide_who_wants_veterans(self):
        for characters, name in (
            ("main", "Soltech Armada"),
            ("alts", "Soltech Armada"),
            ("capital_alts", "Rattini Tribe"),
            # An address from before the question existed.
            (None, "Rattini Tribe"),
        ):
            result = self._bringing(characters)
            self.assertEqual(name, result.best.name)
        # Still offered, for when they have the skill points.
        answers = _answers("big_fleets", "US", "experienced", "big", "main")
        result = match([SOLTECH, RATTINI], answers)
        self.assertEqual([("Rattini Tribe", "need")], _others(result))

    def test_wanting_capitals_is_enough_for_veterans(self):
        result = self._bringing("main", activity="capitals")
        self.assertEqual("Rattini Tribe", result.best.name)

    def test_capitals_count_less_than_size(self):
        result = self._bringing("capital_alts", "small_gangs", "small")
        self.assertEqual("The Dark Tribe", result.best.name)
        self.assertFalse(result.best.fits_characters("capital_alts"))
        self.assertTrue(result.best.fits_characters("alts"))

    def test_only_50m_skill_points_ask_for_a_veteran(self):
        for need, wanted in (
            (Need(quiz.NEED_SKILL_POINTS, 50_000_000), True),
            (Need(quiz.NEED_SKILL_POINTS, 25_000_000), False),
            (Need(quiz.NEED_SKILL_POINTS), False),
            (Need(quiz.NEED_KILLS), False),
            (None, False),
        ):
            corp = _candidate("C", need=need)
            self.assertEqual(wanted, corp.wants_veterans)

    def test_a_new_pilot_is_not_told_miners_fit_other_things(self):
        self.assertFalse(
            EXTRACTION.fits_experience(
                _answers("everything", "US", "new_to_eve", "either")
            )
        )

    def test_size_counts_less_than_when_they_play(self):
        far = _candidate(
            "Far", pilots=10, kill_shares={"small_gangs": 60}, regions=["AU"]
        )
        near = _candidate("Near", pilots=90, kill_shares={"small_gangs": 40})
        result = _match(
            "small_gangs", "US", "experienced", "small", [far, near]
        )
        self.assertEqual("Near", result.best.name)

    def test_a_miss_on_when_is_the_closest_match(self):
        result = _match("mining", "AU", "experienced", "either")
        self.assertEqual("Minmatar Extraction Company", result.best.name)
        self.assertFalse(result.fits)
        self.assertEqual([("Rattini Tribe", "when")], _others(result))

    def test_others_always_fly_when_the_pilot_plays(self):
        for answers in product(
            (*quiz.KILL_SHARES, "black_ops", "capitals", "mining"),
            ("US", "EU", "AU"),
            ("new_to_eve", "new_to_pvp", "experienced"),
            ("small", "big", "either"),
        ):
            result = _match(*answers)
            self.assertLessEqual(len(result.others), 2)
            for other in result.others:
                self.assertIn(answers[1], other.candidate.regions)
                self.assertIsNot(result.best, other.candidate)
                self.assertFalse(other.candidate.academy)

    def test_the_academy_is_only_for_pilots_new_to_eve(self):
        for experience in ("new_to_pvp", "experienced"):
            result = _match("everything", "AU", experience, "big")
            self.assertFalse(result.best.academy)

    def test_a_closed_academy_leaves_the_next_best(self):
        result = _match(
            "small_gangs", "US", "new_to_eve", "big", [SOLTECH, RATTINI]
        )
        self.assertEqual("Soltech Armada", result.best.name)
        self.assertEqual([("Rattini Tribe", "need")], _others(result))

    def test_nobody_recruiting(self):
        self.assertIsNone(_match("everything", "US", "experienced", "big", []))

    def test_a_tie_goes_to_more_of_what_they_want(self):
        less = _candidate("A", pilots=50, kill_shares={"small_gangs": 45})
        more = _candidate("B", pilots=50, kill_shares={"small_gangs": 60})
        result = _match(
            "small_gangs", "US", "experienced", "big", [less, more]
        )
        self.assertEqual("B", result.best.name)
        self.assertEqual([("A", "also_fits")], _others(result))

    def test_limits(self):
        corp = _candidate(
            "C",
            pilots=40,
            activity_pilots={"mining": 10, "capitals": 9},
            kill_shares={"small_gangs": 34, "big_fleets": 30},
        )
        self.assertFalse(corp.fits_activity("small_gangs"))
        self.assertTrue(corp.fits_activity("big_fleets"))
        self.assertTrue(corp.fits_activity("mining"))
        self.assertFalse(corp.fits_activity("capitals"))
        self.assertFalse(corp.fits_activity("black_ops"))
        self.assertTrue(corp.fits_size("big"))
        self.assertFalse(corp.fits_size("small"))
        two = _candidate("D", pilots=2, activity_pilots={"mining": 2})
        self.assertFalse(two.fits_activity("mining"))

    def test_without_stats_nothing_measured_fits(self):
        corp = _candidate("E")
        for activity in ("small_gangs", "big_fleets", "mining"):
            self.assertFalse(corp.fits_activity(activity))
        self.assertFalse(corp.fits_size("small"))
        self.assertTrue(corp.fits_size("either"))


def _kills(**hours) -> list[int]:
    """Kills by EVE hour of the week: h41=300 is Tuesday 17:00."""
    row = [0] * 168
    for hour, kills in hours.items():
        row[int(hour[1:])] = kills
    return row


class WhenTestCase(SimpleTestCase):
    """The times a pilot picked, as EVE hours, and who flies in them."""

    def _hours(self, *when, offset=0):
        return {
            hour: played
            for hour, played in enumerate(
                quiz_times.hours_played(when, offset)
            )
            if played
        }

    def _playtime(self, candidates, *when, offset=0):
        answers = Answers("everything", when, "experienced", "either")
        answers = replace(answers, offset=offset)
        return match(candidates, answers).playtime

    def test_every_pick_together_is_the_whole_week(self):
        for offset in (0, -300, 330, 345, -840, 840):
            hours = quiz_times.hours_played(quiz_times.WHEN_CHOICES, offset)
            self.assertEqual(168, len(hours))
            for played in hours:
                self.assertAlmostEqual(1, played)

    def test_a_pick_moves_to_eve_time_and_its_day(self):
        # Saturday and Sunday mornings in Berlin start at 05:00 EVE time.
        saturday = 5 * 24
        self.assertEqual(
            {
                day + hour: 1
                for day in (saturday, saturday + 24)
                for hour in range(5, 11)
            },
            self._hours("weekend_mornings", offset=60),
        )
        # New York's Friday evening ends on Saturday in EVE time.
        evenings = self._hours("weekday_evenings", offset=-300)
        self.assertIn(4 * 24 + 23, evenings)
        self.assertIn(saturday + 3, evenings)
        self.assertNotIn(saturday + 4, evenings)
        # Sydney's Monday morning is still Sunday in EVE time.
        self.assertIn(6 * 24 + 20, self._hours("weekday_mornings", offset=600))

    def test_a_late_night_belongs_to_the_day_it_starts_on(self):
        nights = self._hours("weekday_late_nights")
        # Friday 23:00 to Saturday 06:00, and not Sunday 23:00 onwards.
        self.assertIn(4 * 24 + 23, nights)
        self.assertIn(5 * 24 + 5, nights)
        self.assertNotIn(6 * 24 + 23, nights)
        self.assertNotIn(2, nights)
        # Sunday's goes on into Monday, the start of the row.
        self.assertIn(2, self._hours("weekend_late_nights"))

    def test_half_an_hour_off_eve_time_counts_half_the_edges(self):
        # India's evening is 12:30 to 17:30 EVE time.
        hours = self._hours("weekday_evenings", offset=330)
        monday = [hours.get(hour, 0) for hour in range(11, 19)]
        self.assertEqual([0, 0.5, 1, 1, 1, 1, 0.5, 0], monday)

    def test_the_same_pick_twice_counts_once(self):
        self.assertEqual(
            self._hours("weekday_evenings"),
            self._hours("weekday_evenings", "weekday_evenings"),
        )

    def test_regions_whose_evening_it_is(self):
        for when, offset, regions in (
            ("weekday_evenings", -300, ["US"]),
            ("weekend_evenings", 60, ["EU"]),
            ("weekday_evenings", 600, ["AU"]),
            ("weekday_mornings", 600, ["US"]),
            ("weekday_late_nights", 60, ["US"]),
            ("weekday_late_nights", -300, ["AU"]),
        ):
            self.assertEqual(
                regions, quiz_times.regions_played((when,), offset)
            )
        self.assertEqual(
            ["US", "EU"],
            quiz_times.regions_played(
                ("weekday_evenings", "weekday_late_nights"), 60
            ),
        )

    def test_fits_from_the_median_share_of_kills(self):
        # 20%, 40% and 60% of their kills on Monday at 18:00.
        corps = [
            _candidate(name, kill_hours=_kills(h18=share, h3=1000 - share))
            for name, share in (("Low", 200), ("Middle", 400), ("High", 600))
        ]
        playtime = self._playtime(corps, "weekday_evenings")
        self.assertEqual(0.4, playtime.median_share)
        self.assertEqual(
            [False, True, True], [c.fits_when(playtime) for c in corps]
        )

    def test_no_kills_in_those_hours_never_fits(self):
        corp = _candidate("Alone", kill_hours=_kills(h3=1000))
        playtime = self._playtime([corp], "weekday_evenings")
        self.assertFalse(corp.fits_when(playtime))
        self.assertTrue(
            corp.fits_when(self._playtime([corp], "weekend_late_nights"))
        )

    def test_too_few_kills_match_on_the_listed_timezones(self):
        few = _candidate(
            "Few", kill_hours=_kills(h3=299), region_pilots={"US": 7}
        )
        enough = _candidate("Enough", kill_hours=_kills(h3=300))
        new_york = self._playtime(
            [few, enough], "weekday_evenings", offset=-300
        )
        self.assertIsNone(few.kills_share(new_york.hours))
        self.assertTrue(few.fits_when(new_york))
        self.assertEqual(7, few.pilots_when(new_york))
        self.assertEqual(
            0.0,
            enough.kills_share(
                self._playtime([enough], "weekday_evenings").hours
            ),
        )
        berlin = self._playtime([few], "weekday_evenings", offset=60)
        self.assertFalse(few.fits_when(berlin))
        self.assertEqual(0, few.pilots_when(berlin))
        # One of several picks is enough, and the busiest timezone is named.
        both = replace(
            few, regions=["US", "EU"], region_pilots={"US": 7, "EU": 9}
        )
        several = self._playtime(
            [both], "weekday_evenings", "weekday_late_nights", offset=60
        )
        self.assertTrue(few.fits_when(several))
        self.assertEqual("EU", both.region_played(several))

    def test_kills_decide_the_points_the_tie_and_the_others(self):
        busy, busier, elsewhere = (
            _candidate(name, pilots=50, kill_hours=_kills(**hours))
            for name, hours in (
                ("Busy", {"h18": 500, "h3": 500}),
                ("Busier", {"h18": 700, "h3": 300}),
                ("Elsewhere", {"h18": 1, "h3": 999}),
            )
        )
        result = match(
            [elsewhere, busy, busier],
            Answers(
                "everything", ("weekday_evenings",), "experienced", "either"
            ),
        )
        self.assertIs(busier, result.best)
        self.assertTrue(result.fits)
        self.assertEqual([("Busy", "also_fits")], _others(result))

    def test_what_they_want_to_do_leaves_the_median_alone(self):
        miners = _candidate("M", mines=True, kill_hours=_kills(h18=1000))
        other = _candidate("O", kill_hours=_kills(h18=500, h3=500))
        for activity in ("mining", "small_gangs"):
            answers = Answers(
                activity, ("weekday_evenings",), "experienced", "either"
            )
            found = match([miners, other], answers)
            self.assertEqual(0.75, found.playtime.median_share)


@override_settings(SHARED_SECRET=SECRET)
class QuizApiTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = Client()
        self.alliance = EveAlliance.objects.create(
            alliance_id=99011978, name="Minmatar Fleet Alliance"
        )
        self.associates = EveAlliance.objects.create(
            alliance_id=99012009, name="Minmatar Fleet Associates"
        )
        self.stats = {}
        patcher = patch.object(
            quiz_corporations,
            "corporation_stats",
            side_effect=self.stats.get,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _corporation(self, corporation_id, name, **values):
        values.setdefault("alliance", self.alliance)
        values.setdefault("timezones", "USTZ (22:00 - 02:00)")
        return EveCorporation.objects.create(
            corporation_id=corporation_id, name=name, **values
        )

    def _get(self, **answers):
        quiz_corporations.CANDIDATES.release()
        cache.delete(quiz_corporations.CANDIDATES.key())
        return self.client.get(
            "/api/recruitment/quiz/match",
            {
                "activity": "small_gangs",
                "when": "weekday_evenings",
                "offset": -300,
                "experience": "new_to_pvp",
                "size": "big",
                **answers,
            },
        )

    def _post(self, secret=SECRET, **values):
        return self.client.post(
            "/api/recruitment/quiz/results",
            {
                "activity": "mining",
                "when": ["weekday_evenings"],
                "offset": 60,
                "experience": "experienced",
                "size": "either",
                "client_ip": "203.0.113.7",
                "user_agent": BROWSER,
                **values,
            },
            content_type="application/json",
            headers={"X-Shared-Secret": secret},
        )

    def test_match_is_public_and_says_what_each_answer_found(self):
        self._corporation(
            1, "Soltech Armada", new_pilots_line="Free ships in their hangars"
        )
        self.stats[1] = {
            "human_count": 108,
            "public_summary": {
                "kills": {
                    "killmails": 200,
                    "slices": [
                        {"key": "solo", "count": 40},
                        {"key": "small_gang", "count": 102},
                        {"key": "fleet", "count": 58},
                    ],
                }
            },
            "activity_pilots": {"mining": 13},
        }
        response = self._get()
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertTrue(body["fits"])
        corporation = body["corporation"]
        self.assertEqual(51, corporation["activity_measure"])
        self.assertEqual(["US"], corporation["regions"])
        self.assertEqual(108, corporation["pilots"])
        self.assertEqual(
            "Free ships in their hangars", corporation["new_pilots_line"]
        )
        self.assertEqual([], body["others"])

    def test_match_says_how_much_they_fly_when_the_pilot_plays(self):
        for corporation_id, share in ((1, 460), (2, 440)):
            self._corporation(corporation_id, f"Corp {corporation_id}")
            heatmap = [[0] * 24 for _ in range(7)]
            # Monday evening in New York is Tuesday 01:00 in EVE time.
            heatmap[1][1] = share
            heatmap[2][12] = 1000 - share
            self.stats[corporation_id] = {"about": {"heatmap": heatmap}}
        self._corporation(3, "Quiet")
        body = self._get(
            activity="everything",
            when=["weekday_evenings", "weekend_mornings"],
        ).json()
        self.assertEqual("Corp 1", body["corporation"]["corporation_name"])
        self.assertTrue(body["corporation"]["fits_when"])
        self.assertEqual(46, body["corporation"]["when_kills"])
        # Too few kills: matched on its timezone, after those with kills.
        quiet = body["others"][0]
        self.assertEqual("Quiet", quiet["corporation_name"])
        self.assertIsNone(quiet["when_kills"])
        self.assertEqual("US", quiet["region"])

    def test_times_that_are_not_an_answer(self):
        self._corporation(1, "Open")
        for refused in (
            {"when": "evenings"},
            {"when": []},
            {"offset": 841},
            {"offset": -841},
        ):
            self.assertEqual(422, self._get(**refused).status_code)
        self.assertEqual(200, self._get(offset=840).status_code)

    def test_a_result_keeps_every_time_and_its_regions(self):
        picked = ["weekend_late_nights", "weekday_evenings"]
        for when in (picked, picked[::-1]):
            self.assertEqual(201, self._post(when=when).status_code)
        result = QuizResult.objects.get()
        self.assertEqual("weekday_evenings,weekend_late_nights", result.when)
        self.assertEqual("US,EU", result.region)
        self._post(when=list(quiz_times.WHEN_CHOICES), client_ip="1.1.1.1")
        everything = QuizResult.objects.latest("pk")
        self.assertEqual(",".join(quiz_times.WHEN_CHOICES), everything.when)
        everything.full_clean(exclude=["outreach", "corporation"])

    def test_black_ops_says_whether_never_how_many(self):
        self._corporation(1, "Hunters")
        self.stats[1] = {
            "human_count": 20,
            "activity_pilots": {"black_ops": 9},
        }
        found = self._get(activity="black_ops").json()["corporation"]
        self.assertTrue(found["fits_activity"])
        self.assertIsNone(found["activity_measure"])

    def test_matching_costs_the_same_for_many_corporations(self):
        for number in range(1, 6):
            self._corporation(number, f"Corp {number}")
        with self.assertNumQueries(4):
            self._get()
        url = "/api/recruitment/quiz/match"
        answers = {
            "activity": "mining",
            "when": "weekday_evenings",
            "offset": 60,
            "experience": "experienced",
            "size": "big",
        }
        with self.assertNumQueries(0):
            self.assertEqual(200, self.client.get(url, answers).status_code)

    def test_who_can_be_a_result(self):
        self._corporation(1, "Open")
        self._corporation(2, "Closed", recruitment_active=False)
        self._corporation(3, "No timezones", timezones="")
        self._corporation(4, "Other alliance", alliance=None)
        self._corporation(5, "Associate", alliance=self.associates)
        self._corporation(
            6, "Miner", alliance=self.associates, activity_focus="mining"
        )
        self.assertEqual(
            ["Miner", "Open"],
            [c.name for c in quiz_corporations.quiz_candidates()],
        )
        self.assertEqual(
            ["Miner"],
            [c.name for c in quiz_corporations.quiz_candidates() if c.mines],
        )

    def test_only_required_rules_stop_a_new_pilot(self):
        soft = self._corporation(1, "Soft")
        hard = self._corporation(2, "Hard")
        for corporation, importance in (
            (soft, "preferred"),
            (hard, "required"),
        ):
            CorporationRequirement.objects.create(
                corporation=corporation,
                kind="skill_points",
                params={"minimum": 50_000_000},
                who="main",
                importance=importance,
            )
        needs = {c.name: c.need for c in quiz_corporations.quiz_candidates()}
        self.assertIsNone(needs["Soft"])
        self.assertEqual(Need("skill_points", 50_000_000), needs["Hard"])
        body = self._get().json()
        self.assertEqual("Soft", body["corporation"]["corporation_name"])
        self.assertEqual("need", body["others"][0]["reason"])
        self.assertEqual(
            {"kind": "skill_points", "amount": 50_000_000},
            body["others"][0]["need"],
        )

    def test_match_says_whether_it_flies_the_pilots_capitals(self):
        self._corporation(1, "Dreads")
        self.stats[1] = {"human_count": 20, "activity_pilots": {"capitals": 9}}
        found = self._get(experience="experienced", characters="capital_alts")
        corporation = found.json()["corporation"]
        self.assertTrue(corporation["fits_characters"])
        self.assertEqual(9, corporation["capital_pilots"])
        self.assertEqual(422, self._get(characters="many").status_code)

    def test_a_result_keeps_what_the_pilot_brings(self):
        self.assertEqual(201, self._post(characters="alts").status_code)
        self.assertEqual("alts", QuizResult.objects.get().characters)
        self.assertEqual(201, self._post(characters=None).status_code)
        self.assertEqual(1, QuizResult.objects.filter(characters="").count())

    def test_unknown_answers_and_nobody_recruiting(self):
        self.assertEqual(422, self._get(activity="hauling").status_code)
        self.assertEqual(404, self._get().status_code)

    def test_only_the_website_records_a_result(self):
        self.assertEqual(403, self._post(secret="wrong").status_code)
        for refused in (
            {"when": ["evenings"]},
            {"when": []},
            {"offset": 9999},
        ):
            self.assertEqual(422, self._post(**refused).status_code)
        self.assertEqual(0, QuizResult.objects.count())

    def test_a_result_keeps_its_link_and_corporation(self):
        corporation = self._corporation(1, "Miner")
        link = ScoutOutreach.objects.create(
            code="abc234", surface="other", name="Dec 23"
        )
        response = self._post(code="ABC234", corporation_id=1)
        self.assertEqual(201, response.status_code)
        result = QuizResult.objects.get()
        self.assertEqual(
            (link, corporation), (result.outreach, result.corporation)
        )
        self.assertNotIn("203.0.113.7", result.visitor)
        # No link, or one we don't know: still a finished quiz.
        self.assertEqual(201, self._post(code="nope").status_code)
        self.assertEqual(
            1, QuizResult.objects.filter(outreach__isnull=True).count()
        )

    def test_opening_the_same_result_again_keeps_the_first(self):
        self._corporation(1, "Miner")
        for _ in range(2):
            self._post(corporation_id=1)
        self.assertEqual(1, QuizResult.objects.count())
        self._post(corporation_id=1, client_ip="203.0.113.8")
        self.assertEqual(2, QuizResult.objects.count())

    def test_link_results_count_people_once_and_leave_out_bots(self):
        self._corporation(1, "Miner")
        link = ScoutOutreach.objects.create(
            code="abc234", surface="other", name="Dec 23"
        )
        quiet = ScoutOutreach.objects.create(
            code="def567", surface="other", name="Dec 24"
        )
        for visitor, is_bot, target in (
            ("a", False, "quiz"),
            ("a", False, "quiz"),
            ("b", False, "quiz"),
            ("c", False, "discord"),
            ("d", True, "quiz"),
        ):
            ScoutOutreachClick.objects.create(
                outreach=link, target=target, visitor=visitor, is_bot=is_bot
            )
        self._post(code="abc234", corporation_id=1)
        self._post(code="abc234", corporation_id=1)
        self._post(
            code="abc234", corporation_id=1, client_ip="1.1.1.1", user_agent=""
        )
        for name, status in (("x", "accepted"), ("y", "pending")):
            EveCorporationApplication.objects.create(
                user=User.objects.create(username=name),
                corporation_id=1,
                status=status,
                outreach=link,
            )
        with self.assertNumQueries(4):
            results = link_results([link.pk, quiet.pk])
        self.assertEqual(
            {
                "quiz_opened": 2,
                "quiz_finished": 1,
                "applied": 2,
                "accepted": 1,
                "matches": {"Miner": 1},
                "matched": [
                    {
                        "corporation_id": 1,
                        "corporation_name": "Miner",
                        "pilots": 1,
                    }
                ],
            },
            results[link.pk],
        )
        self.assertEqual(0, results[quiet.pk]["quiz_opened"])
        rows = {row["name"]: row for row in outreach_stats(30)}
        self.assertEqual("", rows["Dec 23"]["thread_url"])
        self.assertEqual(2, rows["Dec 23"]["applied"])

    def test_old_named_links_stay_in_the_list(self):
        ScoutOutreach.objects.create(
            code="old234", surface="evejobs", thread_url="https://a.example/1"
        )
        ScoutOutreach.objects.create(
            code="own234", surface="other", name="Our post"
        )
        ScoutOutreach.objects.update(
            created_at=timezone.now() - timedelta(days=400)
        )
        self.assertEqual(
            {"own234", "apply"}, {row["code"] for row in outreach_stats(30)}
        )

    def test_the_bot_has_its_link(self):
        self.assertEqual(
            "discord", ScoutOutreach.objects.get(code="apply").surface
        )

    def test_an_application_keeps_the_link_it_came_through(self):
        self._corporation(1, "Miner")
        link = ScoutOutreach.objects.create(
            code="abc234", surface="other", name="Dec 23"
        )
        character = EveCharacter.objects.create(
            character_id=5001, character_name="Miner", user=self.user
        )
        EvePlayer.objects.update_or_create(
            user=self.user, defaults={"primary_character": character}
        )
        response = self.client.post(
            "/api/applications/corporations/1/applications",
            {"description": "Hello", "via": "abc234"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual(
            link, EveCorporationApplication.objects.get().outreach
        )

    def test_admin_makes_named_links_and_shows_what_came_of_them(self):
        admin = site.get_model_admin(ScoutOutreach)
        request = RequestFactory().get("/")
        request.user = User.objects.create_superuser("boss")
        for name in ("Dec 23", "Dec 24"):
            admin.save_model(
                request,
                ScoutOutreach(name=name, surface="other"),
                form=None,
                change=False,
            )
        link = ScoutOutreach.objects.get(name="Dec 23")
        self.assertEqual(request.user, link.created_by)
        self.assertTrue(
            admin.quiz_link(link).endswith(f"/go/{link.code}/quiz")
        )
        client = Client()
        client.force_login(request.user)
        for url in ("", "add/", f"{link.pk}/change/"):
            page = client.get(f"/admin/recruitment/scoutoutreach/{url}")
            self.assertEqual(200, page.status_code)
