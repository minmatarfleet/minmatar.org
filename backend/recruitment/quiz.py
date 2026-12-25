"""The corporation quiz's matching rule (#3838).

The answers and what each corporation looks like go in; one corporation, a
line per answer and up to two others come out. Nothing here reads the
database: ``quiz_corporations`` loads the corporations.
See docs/applications/corporation-quiz.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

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
REGION_POINTS = 3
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

# A corporation that requires this many wants pilots with capitals.
VETERAN_SKILL_POINTS = 50_000_000

MAX_OTHERS = 2

NEED_KILLS = "kills"
NEED_SKILL_POINTS = "skill_points"
NEED_SHIPS = "ships"

REASON_NEED = "need"
REASON_AFTER_ACADEMY = "after_academy"
REASON_REGION = "region"
REASON_ALSO_FITS = "also_fits"


@dataclass(frozen=True)
class Answers:
    activity: str
    region: str
    experience: str
    size: str
    # None when they weren't asked.
    characters: str | None = None

    @property
    def flies_capitals(self) -> bool:
        return self.activity == CAPITALS or self.characters == CAPITAL_ALTS


@dataclass(frozen=True)
class Need:
    """The required rule that stops a pilot who is new to PvP."""

    kind: str
    amount: int | None = None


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

    def fits_region(self, region: str) -> bool:
        return region in self.regions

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

    def points(self, answers: Answers) -> int:
        return (
            EXPERIENCE_POINTS * self.fits_experience(answers)
            + ACTIVITY_POINTS * self.fits_activity(answers.activity)
            + REGION_POINTS * self.fits_region(answers.region)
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


def _ranked(candidates: list[Candidate], answers: Answers) -> list[Candidate]:
    """Most points first. A tie goes to the corporation that does more of
    what they want, then to the one with more pilots when they play."""
    return sorted(
        candidates,
        key=lambda c: (
            -c.points(answers),
            -c.activity_measure(answers.activity),
            -c.region_pilots.get(answers.region, 0),
            c.name,
        ),
    )


def _reason(other: Candidate, best: Candidate, answers: Answers) -> str:
    if other.need and not other.fits_experience(answers):
        return REASON_NEED
    if best.academy:
        return REASON_AFTER_ACADEMY
    if not best.fits_region(answers.region) or not other.fits_activity(
        answers.activity
    ):
        return REASON_REGION
    return REASON_ALSO_FITS


def match(candidates: list[Candidate], answers: Answers) -> Match | None:
    """None when there is no corporation to offer."""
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
    ranked = _ranked(rest, ranked_as)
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
    others = [c for c in ranked if c.fits_region(answers.region)][:MAX_OTHERS]
    return Match(
        best=best,
        fits=best.fits_activity(answers.activity)
        and best.fits_region(answers.region),
        others=[Other(c, _reason(c, best, answers)) for c in others],
    )
