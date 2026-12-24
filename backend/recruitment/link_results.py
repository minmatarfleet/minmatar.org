"""What came of each recruitment link: quizzes, applications, matches."""

from __future__ import annotations

from collections import defaultdict

from django.db.models import Count, Q

from applications.models import EveCorporationApplication
from recruitment.models import QuizResult, ScoutOutreach, ScoutOutreachClick

QUIZ_TARGET = "quiz"


def outreach_for_code(code: str) -> ScoutOutreach | None:
    code = (code or "").strip().lower()
    if not code:
        return None
    return ScoutOutreach.objects.filter(code=code).first()


def _per_link(rows) -> dict[int, int]:
    return {row["outreach_id"]: row["n"] for row in rows}


def link_results(outreach_ids) -> dict[int, dict]:
    """Per link: people who opened and finished the quiz, applied and were
    accepted, and the corporations it matched them with (most first), by name
    in `matches` and with their ids in `matched`."""
    ids = list(outreach_ids)
    opened = _per_link(
        ScoutOutreachClick.objects.filter(
            outreach_id__in=ids, target=QUIZ_TARGET, is_bot=False
        )
        .values("outreach_id")
        .annotate(n=Count("visitor", distinct=True))
    )
    human = QuizResult.objects.filter(outreach_id__in=ids, is_bot=False)
    finished = _per_link(
        human.values("outreach_id").annotate(n=Count("visitor", distinct=True))
    )
    matched: dict[int, list[dict]] = defaultdict(list)
    for row in (
        human.filter(corporation__isnull=False)
        .values(
            "outreach_id", "corporation__corporation_id", "corporation__name"
        )
        .annotate(n=Count("visitor", distinct=True))
        .order_by("-n", "corporation__name")
    ):
        matched[row["outreach_id"]].append(
            {
                "corporation_id": row["corporation__corporation_id"],
                "corporation_name": row["corporation__name"],
                "pilots": row["n"],
            }
        )
    applications = {
        row["outreach_id"]: row
        for row in EveCorporationApplication.objects.filter(
            outreach_id__in=ids
        )
        .values("outreach_id")
        .annotate(
            applied=Count("user", distinct=True),
            accepted=Count("user", distinct=True, filter=Q(status="accepted")),
        )
    }
    return {
        pk: {
            "quiz_opened": opened.get(pk, 0),
            "quiz_finished": finished.get(pk, 0),
            "applied": applications.get(pk, {}).get("applied", 0),
            "accepted": applications.get(pk, {}).get("accepted", 0),
            "matches": {
                row["corporation_name"]: row["pilots"]
                for row in matched.get(pk, [])
            },
            "matched": matched.get(pk, []),
        }
        for pk in ids
    }
