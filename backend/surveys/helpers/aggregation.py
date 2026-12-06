"""Compute per-question, per-segment aggregates for a campaign."""

import logging
from collections import defaultdict

from django.db import transaction
from django.db.models import Max, Min

from surveys.constants import SEGMENT_ALL
from surveys.definitions.effective import build_effective_definition
from surveys.models import (
    SurveyAnswer,
    SurveyQuestionAggregate,
    SurveyResponse,
)

logger = logging.getLogger(__name__)


def _segment_keys(response: SurveyResponse) -> list[str]:
    keys = [SEGMENT_ALL]
    if response.corporation_name:
        keys.append(f"corp:{response.corporation_name}")
    if response.tenure_cohort:
        keys.append(f"cohort:{response.tenure_cohort}")
    if response.activity_tier:
        keys.append(f"tier:{response.activity_tier}")
    if response.prime_time:
        keys.append(f"tz:{response.prime_time}")
    return keys


def _accumulate_answer(q, ans, response, counts, numeric, dist):
    """Fold one answer into the running counts/numeric/distribution maps for
    every segment the response belongs to."""
    for seg in _segment_keys(response):
        counts[(ans.question_key, seg)] += 1
        if q.is_numeric() and ans.numeric_value is not None:
            numeric[(ans.question_key, seg)][0] += ans.numeric_value
            numeric[(ans.question_key, seg)][1] += 1
            bucket = str(int(ans.numeric_value))
            dist[(ans.question_key, seg)][bucket] += 1
        elif q.is_matrix() and isinstance(ans.json_value, dict):
            # nested {row: {option: count}}
            for row_key, option in ans.json_value.items():
                dist[(ans.question_key, seg)][f"{row_key}|{option}"] += 1
        elif q.allows_multiple() and isinstance(ans.json_value, list):
            for choice in ans.json_value:
                dist[(ans.question_key, seg)][str(choice)] += 1
        elif ans.choice_value:
            dist[(ans.question_key, seg)][ans.choice_value] += 1


def compute_aggregates(campaign) -> int:
    """Recompute SurveyQuestionAggregate rows for the campaign. Returns the
    number of aggregate rows written."""
    definition = build_effective_definition(campaign)
    if not definition:
        logger.warning("no definition for campaign %s", campaign.pk)
        return 0
    qmap = definition.question_map()

    responses = {r.pk: r for r in campaign.responses.all()}
    if not responses:
        with transaction.atomic():
            campaign.aggregates.all().delete()
            _record_response_count(campaign, 0)
        return 0

    answers = SurveyAnswer.objects.filter(response__campaign=campaign)

    # (question_key, segment_key) -> distribution accumulator
    dist = defaultdict(lambda: defaultdict(float))
    # (question_key, segment_key) -> [sum, count] for numeric means
    numeric = defaultdict(lambda: [0.0, 0])
    counts = defaultdict(int)

    for ans in answers.iterator():
        q = qmap.get(ans.question_key)
        if not q:
            continue
        response = responses.get(ans.response_id)
        if not response:
            continue
        _accumulate_answer(q, ans, response, counts, numeric, dist)

    rows = []
    for (question_key, seg), n in counts.items():
        num = numeric.get((question_key, seg))
        mean = (num[0] / num[1]) if num and num[1] else None
        rows.append(
            SurveyQuestionAggregate(
                campaign=campaign,
                question_key=question_key,
                segment_key=seg,
                n=n,
                mean=mean,
                distribution=dict(dist[(question_key, seg)]),
            )
        )
    with transaction.atomic():
        campaign.aggregates.all().delete()
        SurveyQuestionAggregate.objects.bulk_create(rows)
        _record_response_count(campaign, len(responses))
    return len(rows)


def _record_response_count(campaign, count: int) -> None:
    type(campaign).objects.filter(pk=campaign.pk).update(
        aggregated_response_count=count
    )
    campaign.aggregated_response_count = count


def aggregates_are_stale(campaign) -> bool:
    """True when the stored aggregates no longer match the campaign's
    responses: never computed, a response was added or removed since, or one
    was submitted after the last snapshot (#3409)."""
    if campaign.aggregated_response_count != campaign.responses.count():
        return True
    computed_at = campaign.aggregates.aggregate(oldest=Min("computed_at"))[
        "oldest"
    ]
    if computed_at is None:
        return False
    latest = campaign.responses.aggregate(latest=Max("submitted_at"))["latest"]
    return latest is not None and latest > computed_at


def refresh_stale_aggregates(campaign) -> int:
    """Make sure the campaign has aggregates and return the response count
    they were computed from, so a page shows one count everywhere (#3409).

    A campaign with no aggregates is computed here, as before. Stale ones
    (including snapshots from before the count was kept) are served as they
    are while Celery recomputes them (the task dedupes queued copies), so a
    busy open survey doesn't rescan its answers per request.
    """
    if not aggregates_are_stale(campaign):
        return campaign.aggregated_response_count
    if not campaign.aggregates.exists():
        try:
            compute_aggregates(campaign)
        except Exception:  # pragma: no cover - defensive
            logger.exception("aggregate compute failed for %s", campaign.pk)
    else:
        from surveys.tasks import (  # pylint: disable=import-outside-toplevel
            snapshot_survey_aggregates,
        )

        snapshot_survey_aggregates.delay(campaign.pk)
        campaign.refresh_from_db(fields=["aggregated_response_count"])
    if campaign.aggregated_response_count is None:
        return campaign.responses.count()
    return campaign.aggregated_response_count
