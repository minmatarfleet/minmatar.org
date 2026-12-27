"""The corporation quiz's matching rule (#3838).

The answers and what each corporation looks like go in; one corporation, a
line per answer and up to two others come out. Nothing here reads the
database: ``quiz_corporations`` loads the corporations.
See docs/applications/corporation-quiz.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from statistics import median

from recruitment.quiz_times import hours_played, regions_played

SMALL_GANGS = "small_gangs"
BIG_FLEETS = "big_fleets"
BLACK_OPS = "black_ops"
CAPITALS = "capitals"
MINING = "mining"
EVERYTHING = "everything"
# A mining corporation is never the answer to these.
PVP_ACTIVITIES = (SMALL_GANGS, BIG_FLEETS, BLACK_OPS, CAPITALS)

NEW_TO_EVE = "new_to_eve"
NEW_TO_PVP = "new_to_pvp"
EXPERIENCED = "experienced"

# What an experienced pilot brings. Nobody else is asked.
MAIN = "main"
ALTS = "alts"
CAPITAL_ALTS = "capital_alts"

SMALL = "small"
BIG = "big"
EITHER = "either"

# Points for an answer that fits. The most points come first.
EXPERIENCE_POINTS = 5
ACTIVITY_POINTS = 4
WHEN_POINTS = 3
SIZE_POINTS = 2
# Their capitals only break a tie on the rest.
CHARACTERS_POINTS = 1

# Percent of the corporation's kills in fights of that size. Low enough that a
# corporation that does both fits both.
KILL_SHARES = {SMALL_GANGS: 35, BIG_FLEETS: 30}
# Black ops, capitals and mining: this many pilots, and one in four.
MIN_ACTIVITY_PILOTS = 3
ACTIVITY_PILOTS_ONE_IN = 4
BIG_FROM_PILOTS = 40

# Kills in the cached 90 days (100 a month). With fewer, a corporation is
# matched on the timezones it lists.
MIN_KILLS = 300

# A corporation that requires this many wants pilots with capitals.
VETERAN_SKILL_POINTS = 50_000_000

MAX_OTHERS = 2

NEED_KILLS = "kills"
NEED_SKILL_POINTS = "skill_points"
NEED_SHIPS = "ships"

REASON_NEED = "need"
REASON_AFTER_ACADEMY = "after_academy"
REASON_WHEN = "when"
REASON_ALSO_FITS = "also_fits"


@dataclass(frozen=True)
class Answers:
    activity: str
    # WHEN_CHOICES of recruitment.quiz_times, on the pilot's own clock.
    when: tuple[str, ...]
    experience: str
    size: str
    # None when they weren't asked.
    characters: str | None = None
    # Minutes the pilot's clock is ahead of EVE time.
    offset: int = 0

    @property
    def flies_capitals(self) -> bool:
        return self.activity == CAPITALS or self.characters == CAPITAL_ALTS


@dataclass(frozen=True)
class Need:
    """The required rule that stops a pilot who is new to PvP."""

    kind: str
    amount: int | None = None


@dataclass(frozen=True)
class Playtime:
    """When the pilot plays, in EVE time."""

    # How much of each EVE hour of the week, from Monday 00:00.
    hours: list[float]
    # The regions whose evening is closest to a time they picked.
    regions: list[str]
    # The median corporation's share of kills in those hours, from 0 to 1.
    median_share: float


@dataclass(frozen=True)
class Candidate:
    corporation_id: int
    name: str
    academy: bool = False
    # Its profile says it mines, and nothing else.
    mines: bool = False
    # Everyone in it, alts folded; None until its stats are computed.
    pilots: int | None = None
    # SMALL_GANGS / BIG_FLEETS -> percent of kills.
    kill_shares: dict[str, int] = field(default_factory=dict)
    # BLACK_OPS / CAPITALS / MINING -> pilots who do it.
    activity_pilots: dict[str, int] = field(default_factory=dict)
    regions: list[str] = field(default_factory=list)
    region_pilots: dict[str, int] = field(default_factory=dict)
    # Kills in each EVE hour of the week, from Monday 00:00.
    kill_hours: list[int] = field(default_factory=list)
    need: Need | None = None
    # Its own few words for new pilots; may be empty.
    new_pilots: str = ""

    def activity_measure(self, activity: str) -> int:
        """Percent of kills, or pilots who do it: how much it does this."""
        if activity in KILL_SHARES:
            return self.kill_shares.get(activity, 0)
        return self.activity_pilots.get(activity, 0)

    def fits_activity(self, activity: str) -> bool:
        if activity == EVERYTHING:
            return True
        measure = self.activity_measure(activity)
        if activity in KILL_SHARES:
            return measure >= KILL_SHARES[activity]
        return (
            measure >= MIN_ACTIVITY_PILOTS
            and measure * ACTIVITY_PILOTS_ONE_IN >= (self.pilots or 0)
        )

    def kills_share(self, hours: list[float]) -> float | None:
        """The part of its kills in those hours, from 0 to 1. None when it
        has too few to say."""
        total = sum(self.kill_hours)
        if total < MIN_KILLS:
            return None
        kills = zip(self.kill_hours, hours, strict=True)
        return sum(count * played for count, played in kills) / total

    def region_played(self, playtime: Playtime) -> str | None:
        """The timezone it lists that the pilot plays in; the one with the
        most pilots when there are several."""
        return max(
            (region for region in self.regions if region in playtime.regions),
            key=lambda region: self.region_pilots.get(region, 0),
            default=None,
        )

    def pilots_when(self, playtime: Playtime) -> int:
        region = self.region_played(playtime)
        return self.region_pilots.get(region, 0) if region else 0

    def fits_when(self, playtime: Playtime) -> bool:
        share = self.kills_share(playtime.hours)
        if share is None:
            return self.region_played(playtime) is not None
        return share > 0 and share >= playtime.median_share

    @property
    def wants_veterans(self) -> bool:
        return (
            self.need is not None
            and self.need.kind == NEED_SKILL_POINTS
            and (self.need.amount or 0) >= VETERAN_SKILL_POINTS
        )

    def fits_experience(self, answers: Answers) -> bool:
        if answers.experience == NEW_TO_EVE:
            return self.academy or (
                answers.activity == MINING and self.mines and self.need is None
            )
        if self.academy:
            return False
        if answers.experience == NEW_TO_PVP:
            return self.need is None
        return (
            answers.characters is None
            or answers.flies_capitals
            or not self.wants_veterans
        )

    def fits_characters(self, characters: str | None) -> bool:
        return characters != CAPITAL_ALTS or self.fits_activity(CAPITALS)

    def fits_size(self, size: str) -> bool:
        if size == EITHER:
            return True
        if self.pilots is None:
            return False
        return (self.pilots >= BIG_FROM_PILOTS) == (size == BIG)

    def points(self, answers: Answers, playtime: Playtime) -> int:
        return (
            EXPERIENCE_POINTS * self.fits_experience(answers)
            + ACTIVITY_POINTS * self.fits_activity(answers.activity)
            + WHEN_POINTS * self.fits_when(playtime)
            + SIZE_POINTS * self.fits_size(answers.size)
            + CHARACTERS_POINTS * self.fits_characters(answers.characters)
        )


@dataclass(frozen=True)
class Other:
    candidate: Candidate
    reason: str


@dataclass(frozen=True)
class Match:
    best: Candidate
    # What they want to do and when they play both fit.
    fits: bool
    others: list[Other]
    playtime: Playtime


def _playtime(candidates: list[Candidate], answers: Answers) -> Playtime:
    hours = hours_played(answers.when, answers.offset)
    shares = [c.kills_share(hours) for c in candidates]
    return Playtime(
        hours=hours,
        regions=regions_played(answers.when, answers.offset),
        median_share=median([s for s in shares if s is not None] or [0]),
    )


def _ranked(
    candidates: list[Candidate], answers: Answers, playtime: Playtime
) -> list[Candidate]:
    """Most points first. A tie goes to the corporation that does more of
    what they want, then to the one with more of its kills when they play,
    then to the one with more pilots then."""
    return sorted(
        candidates,
        key=lambda c: (
            -c.points(answers, playtime),
            -c.activity_measure(answers.activity),
            -(c.kills_share(playtime.hours) or 0),
            -c.pilots_when(playtime),
            c.name,
        ),
    )


def _reason(
    other: Candidate, best: Candidate, answers: Answers, playtime: Playtime
) -> str:
    if other.need and not other.fits_experience(answers):
        return REASON_NEED
    if best.academy:
        return REASON_AFTER_ACADEMY
    if not best.fits_when(playtime) or not other.fits_activity(
        answers.activity
    ):
        return REASON_WHEN
    return REASON_ALSO_FITS


def match(candidates: list[Candidate], answers: Answers) -> Match | None:
    """None when there is no corporation to offer."""
    # Before anyone is left out, so that what they want to do doesn't change
    # who flies when they play.
    playtime = _playtime(candidates, answers)
    if answers.activity in PVP_ACTIVITIES:
        candidates = [c for c in candidates if not c.mines]
    academy = next((c for c in candidates if c.academy), None)
    # The Academy is only for pilots new to EVE, and their answer unless they
    # want to mine: it teaches PvP.
    rest = [c for c in candidates if not c.academy]
    ranked_as = answers
    if answers.experience == NEW_TO_EVE:
        # Where they could go next, or first when the Academy is closed.
        ranked_as = replace(answers, experience=NEW_TO_PVP)
    ranked = _ranked(rest, ranked_as, playtime)
    miner = None
    if answers.experience == NEW_TO_EVE and answers.activity == MINING:
        miner = next(
            (c for c in ranked if c.mines and c.need is None),
            None,
        )
    if miner:
        best = miner
        ranked.remove(miner)
    elif answers.experience == NEW_TO_EVE and academy:
        best = academy
    elif ranked:
        best = ranked.pop(0)
    else:
        return None
    others = [c for c in ranked if c.fits_when(playtime)][:MAX_OTHERS]
    return Match(
        best=best,
        fits=best.fits_activity(answers.activity) and best.fits_when(playtime),
        others=[Other(c, _reason(c, best, answers, playtime)) for c in others],
        playtime=playtime,
    )
