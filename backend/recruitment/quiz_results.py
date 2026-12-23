"""Keeping each finished corporation quiz."""

from __future__ import annotations

from eveonline.models import EveCorporation
from recruitment.link_results import outreach_for_code
from recruitment.models import QuizResult
from recruitment.scout_links import hash_visitor, is_bot


def record_quiz_result(
    *,
    answers: dict,
    corporation_id: int | None,
    code: str,
    client_ip: str,
    user_agent: str,
) -> QuizResult:
    """An unknown code still counts as a finished quiz, from no link."""
    return QuizResult.objects.create(
        **answers,
        outreach=outreach_for_code(code),
        corporation=EveCorporation.objects.filter(
            corporation_id=corporation_id
        ).first(),
        visitor=hash_visitor(client_ip),
        is_bot=is_bot(user_agent),
    )
