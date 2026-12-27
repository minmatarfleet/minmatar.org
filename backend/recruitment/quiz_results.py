"""Keeping each finished corporation quiz."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from eveonline.models import EveCorporation
from recruitment.link_results import outreach_for_code
from recruitment.models import QuizResult
from recruitment.quiz_times import WHEN_CHOICES, regions_played
from recruitment.scout_links import hash_visitor, is_bot


def record_quiz_result(
    *,
    answers: dict,
    when: list[str],
    offset: int,
    corporation_id: int | None,
    code: str,
    client_ip: str,
    user_agent: str,
) -> QuizResult:
    """An unknown code still counts as a finished quiz, from no link. Opening
    the same result again within a day keeps the first one."""
    result = {
        **answers,
        "when": ",".join(choice for choice in WHEN_CHOICES if choice in when),
        "region": ",".join(regions_played(tuple(when), offset)),
        "outreach": outreach_for_code(code),
        "corporation": EveCorporation.objects.filter(
            corporation_id=corporation_id
        ).first(),
        "visitor": hash_visitor(client_ip),
        "is_bot": is_bot(user_agent),
    }
    since = timezone.now() - timedelta(days=1)
    kept = QuizResult.objects.filter(**result, created_at__gte=since).first()
    return kept or QuizResult.objects.create(**result)
