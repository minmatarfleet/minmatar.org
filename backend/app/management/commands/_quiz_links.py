"""A quiz link people came through, for Corporation applications > Links
(#3838): five opened it and four finished the quiz. Everything is invented."""

from eveonline.models import EveCorporation
from recruitment.link_results import QUIZ_TARGET
from recruitment.models import QuizResult, ScoutOutreach, ScoutOutreachClick

from ._corporation_applying import ASKING_CORPORATION_ID, MEGACORP_ID


def seed_quiz_links() -> None:
    link = ScoutOutreach.objects.create(
        code="e2e234", surface="eve", name="Holiday roam video"
    )
    for visitor in "abcde":
        ScoutOutreachClick.objects.create(
            outreach=link, target=QUIZ_TARGET, visitor=visitor
        )
    matched = (MEGACORP_ID, MEGACORP_ID, MEGACORP_ID, ASKING_CORPORATION_ID)
    for visitor, corporation_id in zip("abcd", matched):
        QuizResult.objects.create(
            outreach=link,
            corporation=EveCorporation.objects.get(
                corporation_id=corporation_id
            ),
            activity="small_gangs",
            when="weekday_evenings,weekend_evenings",
            region="EU",
            experience="experienced",
            size="small",
            visitor=visitor,
        )
