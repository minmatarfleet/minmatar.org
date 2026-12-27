from datetime import datetime
from typing import Dict, List, Literal, Optional

from ninja import Schema
from pydantic import Field

from recruitment import quiz
from recruitment.quiz_times import MAX_OFFSET, WHEN_CHOICES


class CorporationForumPost(Schema):
    corporation_id: int
    exists: bool
    url: Optional[str] = None
    topic_id: Optional[int] = None
    title: str
    updated_at: Optional[datetime] = None
    last_bumped_at: Optional[datetime] = None


class CorporationForumPostUpdate(Schema):
    # Empty removes the link.
    url: str = ""


class ScoutOutreachRequest(Schema):
    surface: Literal["evejobs", "eve", "forums"]
    thread_url: str
    prospect: str = ""
    seat: str = ""


class ScoutOutreachResponse(Schema):
    code: str
    surface: str
    # A named link has a name and no thread.
    name: str = ""
    # Empty for a named link.
    thread_url: str
    prospect: str
    seat: str
    created_at: datetime
    # Append a target: <link_base>discord, <link_base>learning, ...
    link_base: str
    visitors: int = 0
    first_click_at: Optional[datetime] = None
    # Unique human visitors per target.
    clicks: Dict[str, int] = {}
    # People who opened and finished the corporation quiz through it, then
    # applied and were accepted; and the corporations it matched them with.
    quiz_opened: int = 0
    quiz_finished: int = 0
    applied: int = 0
    accepted: int = 0
    matches: Dict[str, int] = {}


LinkPlace = Literal["evejobs", "eve", "forums", "discord", "pilot", "other"]


class LinkMatch(Schema):
    corporation_id: int
    corporation_name: str
    pilots: int


class NamedLink(Schema):
    """A quiz link with a name, and what came of it."""

    code: str
    name: str
    place: LinkPlace
    # The link to share: my.minmatar.org/go/<code>/quiz.
    url: str
    # The main of whoever made it. None for the bot's own link.
    made_by: Optional[str] = None
    created_at: datetime
    # People, each counted once.
    opened: int = 0
    finished: int = 0
    applied: int = 0
    accepted: int = 0
    # The corporations the quiz matched them with, most first.
    matched: List[LinkMatch] = []


class NamedLinkRequest(Schema):
    place: LinkPlace
    name: str


class NamedLinkRename(Schema):
    name: str


class ScoutClickRequest(Schema):
    code: str
    target: str
    client_ip: str = ""
    user_agent: str = ""


QuizActivity = Literal[
    "small_gangs",
    "big_fleets",
    "black_ops",
    "capitals",
    "mining",
    "everything",
]
# On the pilot's own clock.
QuizWhen = Literal[
    "weekday_mornings",
    "weekend_mornings",
    "weekday_afternoons",
    "weekend_afternoons",
    "weekday_evenings",
    "weekend_evenings",
    "weekday_late_nights",
    "weekend_late_nights",
]
QuizRegion = Literal["US", "EU", "AU"]
QuizExperience = Literal["new_to_eve", "new_to_pvp", "experienced"]
# Only experienced pilots are asked.
QuizCharacters = Literal["main", "alts", "capital_alts"]
QuizSize = Literal["small", "big", "either"]


class QuizNeed(Schema):
    kind: Literal["kills", "skill_points", "ships"]
    # The skill points it asks for.
    amount: Optional[int] = None


class QuizCorporation(Schema):
    """What the result page says about the matched corporation, answer by
    answer. An answer that rules nothing out has no line on the page."""

    corporation_id: int
    corporation_name: str
    fits_activity: bool
    # Percent of kills (small gangs, big fleets) or pilots who do it. Null
    # for black ops: that tribe hides its roster, so its size stays out too.
    activity_measure: int | None
    fits_when: bool
    # Percent of its kills when the pilot plays. Null with too few kills:
    # then it is matched on the timezones it lists.
    when_kills: Optional[int] = None
    regions: List[QuizRegion]
    # The listed timezone the pilot plays in, and who else plays then.
    region: Optional[QuizRegion] = None
    region_pilots: int
    fits_experience: bool
    need: Optional[QuizNeed] = None
    # Its own few words for new pilots; may be empty.
    new_pilots_line: str
    # Whether it flies capitals, for a pilot who has them.
    fits_characters: bool
    capital_pilots: int
    fits_size: bool
    # None until its stats are computed.
    pilots: Optional[int] = None


class QuizOther(Schema):
    corporation_id: int
    corporation_name: str
    reason: Literal["need", "after_academy", "when", "also_fits"]
    need: Optional[QuizNeed] = None
    # As on QuizCorporation.
    when_kills: Optional[int] = None
    region: Optional[QuizRegion] = None
    region_pilots: int


class QuizMatch(Schema):
    # False: their closest match, because what they want to do or when they
    # play doesn't fit.
    fits: bool
    corporation: QuizCorporation
    others: List[QuizOther]


class QuizAnswers(Schema):
    activity: QuizActivity
    when: List[QuizWhen] = Field(min_length=1, max_length=len(WHEN_CHOICES))
    # Minutes the pilot's clock is ahead of EVE time.
    offset: int = Field(0, ge=-MAX_OFFSET, le=MAX_OFFSET)
    experience: QuizExperience
    size: QuizSize
    characters: Optional[QuizCharacters] = None


class QuizResultRequest(QuizAnswers):
    corporation_id: Optional[int] = None
    # The code of the recruitment link they came through.
    code: str = ""
    client_ip: str = ""
    user_agent: str = ""


def quiz_match_response(
    result: quiz.Match, answers: quiz.Answers
) -> QuizMatch:
    best = result.best
    playtime = result.playtime
    return QuizMatch(
        fits=result.fits,
        corporation=QuizCorporation(
            corporation_id=best.corporation_id,
            corporation_name=best.name,
            fits_activity=best.fits_activity(answers.activity),
            activity_measure=(
                None
                if answers.activity == quiz.BLACK_OPS
                else best.activity_measure(answers.activity)
            ),
            fits_when=best.fits_when(playtime),
            when_kills=_when_kills(best, playtime),
            regions=best.regions,
            region=best.region_played(playtime),
            region_pilots=best.pilots_when(playtime),
            fits_experience=best.fits_experience(answers),
            need=_need(best),
            new_pilots_line=best.new_pilots,
            fits_characters=best.fits_characters(answers.characters),
            capital_pilots=best.activity_measure(quiz.CAPITALS),
            fits_size=best.fits_size(answers.size),
            pilots=best.pilots,
        ),
        others=[
            QuizOther(
                corporation_id=other.candidate.corporation_id,
                corporation_name=other.candidate.name,
                reason=other.reason,
                need=_need(other.candidate),
                when_kills=_when_kills(other.candidate, playtime),
                region=other.candidate.region_played(playtime),
                region_pilots=other.candidate.pilots_when(playtime),
            )
            for other in result.others
        ],
    )


def _when_kills(
    candidate: quiz.Candidate, playtime: quiz.Playtime
) -> int | None:
    share = candidate.kills_share(playtime.hours)
    return None if share is None else round(100 * share)


def _need(candidate: quiz.Candidate) -> QuizNeed | None:
    if candidate.need is None:
        return None
    return QuizNeed(kind=candidate.need.kind, amount=candidate.need.amount)
