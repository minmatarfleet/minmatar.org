"""Saved build plans: making one, where it stands, and moving it on.

The pilot moves a plan from stage to stage. For the stages with jobs the site
helps: it sees jobs the pilot's characters started once ESI told us about all
of them, else it works out from their job slots when everything is ready.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.models import (
    EveCharacter,
    EveCharacterIndustryJob,
    EveCorporationIndustryJob,
)
from industry.helpers.build_batch import BatchRequest, build_batch
from industry.helpers.build_options import (
    JITA as JITA_SELL,
    JITA_BUY,
    STAGING,
    Refiner,
)
from industry.helpers.build_profit import (
    margin_percent,
    refine_rate,
)
from industry.helpers.build_work import (
    BUY,
    JOB_STAGES,
    ORDER,
    REFINE,
    SELL,
    plan_work,
)
from industry.helpers.compressed_ore import refined_output
from industry.helpers.job_slots import (
    Worker,
    share_jobs,
    stage_seconds,
    workers,
)
from industry.helpers.refiners import own_refiners, pick_refiner
from industry.helpers.reported_facilities import list_facilities
from industry.helpers.sell_markets import (
    BUY_ORDER_FEES_PERCENT,
    SELLING_FEES_PERCENT,
    pick_market,
    sell_markets,
)
from industry.helpers.stored_data import stored_data
from industry.helpers.type_breakdown import ACTIVITY_REACTION
from industry.models import SavedBuildPlan
from notifications.service import notify_user
from notifications.types.industry import BUILD_PLAN_READY

# Open plans a pilot can have.
MAX_PLANS = 20
JITA = "Jita"
# Jobs started this long before the pilot moved on to their stage still count.
STARTED_EARLY = timedelta(days=1)
# A plan nobody touched for this long isn't watched any more.
FOLLOWED_FOR = timedelta(days=90)
# ESI reports reactions as activity 9 or 11.
ESI_REACTIONS = (9, ACTIVITY_REACTION)


logger = logging.getLogger(__name__)


class PlanError(ValueError):
    """Something the pilot can put right, in words for them."""


# Making and changing --------------------------------------------------------


def plan_fields(request: BatchRequest, refiner: Optional[int]) -> dict:
    """The plan's own fields for a request. Raises LookupError when nothing
    makes an item, PlanError when no location makes them all."""
    result = build_batch(replace(request, with_inventions=False))
    key = result["location"]
    if key is None:
        raise PlanError("No location makes all of these")
    here = next(row for row in result["locations"] if row["key"] == key)
    # The amounts of a usual batch, filled in.
    choices = tuple(
        replace(choice, quantity=item["quantity"])
        for choice, item in zip(request.items, result["items"])
    )
    return {
        "items": [
            {
                "type_id": choice.type_id,
                "quantity": choice.quantity,
                "decryptor": choice.decryptor,
                # Their own blueprint is looked up again.
                "me": None if choice.owned else choice.me,
                "te": None if choice.owned else choice.te,
                "use_own": choice.use_own,
            }
            for choice in choices
        ],
        "build": list(request.options.build),
        "buy": list(request.options.buy),
        "location": key,
        "refiner": refiner,
        "work": {
            "items": [
                {
                    "type_id": item["type_id"],
                    "name": item["name"],
                    "is_ship": item["is_ship"],
                    "quantity": item["quantity"],
                    "sells_in": item["market"]["system_name"] or JITA,
                    "market": item["market"]["key"],
                    "days_to_sell": item["market"]["days_to_sell"],
                }
                for item in result["items"]
            ],
            "system_name": here["system_name"],
            "cost_isk": here["cost_isk"],
            "profit_isk": here["profit_isk"],
            "margin_percent": here["margin_percent"],
            "stages": plan_work(replace(request, items=choices), key),
        },
    }


def save_plan(user: User, fields: dict) -> SavedBuildPlan:
    """Saves what `plan_fields` worked out as a new plan."""
    with transaction.atomic():
        # One at a time, so two tabs can't both take the last place.
        User.objects.select_for_update().get(pk=user.pk)
        if open_plans(user).count() >= MAX_PLANS:
            raise PlanError(
                f"You have {MAX_PLANS} plans. Finish or delete one first"
            )
        return SavedBuildPlan.objects.create(
            user=user, stage_since=timezone.now(), **fields
        )


def _blueprints(*stages: dict) -> Set[int]:
    return {
        row["blueprint_type_id"]
        for stage in stages
        for row in stage.get("jobs", [])
    }


def _same_place(old: List[dict], stage: int, new: List[dict]) -> int:
    """Where a pilot who got to ``stage`` of the old stages is in the new
    ones: the same kind, else the first one that comes after. Of several
    rounds, the first with a job the pilot didn't get to yet."""
    kind = old[stage]["kind"]
    same = [n for n, row in enumerate(new) if row["kind"] == kind]
    if same:
        done = _blueprints(*old[:stage])
        return next((n for n in same if _blueprints(new[n]) - done), same[-1])
    return next(
        number
        for number, row in enumerate(new)
        if ORDER.index(row["kind"]) > ORDER.index(kind)
    )


def _reset_jobs(plan: SavedBuildPlan) -> None:
    plan.stage_since = timezone.now()
    plan.jobs_started_at = None
    plan.jobs_ready_at = None
    plan.pinged = False


def change_plan(plan: SavedBuildPlan, fields: dict) -> None:
    """Puts what `plan_fields` worked out in a plan. The pilot stays where
    they were, but jobs have to be started again when they are others."""
    old = plan.work["stages"]
    for name, value in fields.items():
        setattr(plan, name, value)
    new = plan.work["stages"]
    before = old[plan.stage]
    plan.stage = _same_place(old, plan.stage, new)
    if new[plan.stage].get("jobs") != before.get("jobs"):
        _reset_jobs(plan)
    plan.save()


# Where it stands ------------------------------------------------------------


def open_plans(user: User):
    return SavedBuildPlan.objects.filter(user=user, finished_at__isnull=True)


@dataclass(frozen=True)
class JobRun:
    """What one character has running, or waiting to be delivered."""

    character_id: Optional[int]
    character_name: str
    jobs: int
    started_at: datetime
    ready_at: datetime


@dataclass(frozen=True)
class Running:
    started_at: datetime
    ready_at: datetime
    runs: List[JobRun] = field(default_factory=list)
    # Seen in EVE, instead of worked out from when the pilot started them.
    seen: bool = False
    job_ids: List[int] = field(default_factory=list)
    # The pilot already collected everything.
    delivered: bool = False


def _last_activity(jobs: List[dict]) -> List[dict]:
    """The jobs that end the stage: inventing, not the copying before it."""
    return [
        row for row in jobs if row["activity_id"] == jobs[-1]["activity_id"]
    ]


def _seen_jobs(plan: SavedBuildPlan, jobs: List[dict]) -> Optional[Running]:
    """The stage's jobs as ESI has them, or None until all of them are
    there. Jobs that counted for another plan don't count again."""
    wanted: Dict[int, int] = defaultdict(int)
    for row in _last_activity(jobs):
        wanted[row["blueprint_type_id"]] += row["jobs"] * row["runs"]
    activity = jobs[-1]["activity_id"]
    names = dict(
        EveCharacter.objects.filter(user_id=plan.user_id).values_list(
            "character_id", "character_name"
        )
    )
    since = max(plan.created_at, plan.stage_since - STARTED_EARLY)
    taken = {
        job_id
        for job_ids in SavedBuildPlan.objects.filter(
            Q(finished_at__isnull=True) | Q(finished_at__gte=since),
            user_id=plan.user_id,
        )
        .exclude(pk=plan.pk)
        .values_list("job_ids", flat=True)
        for job_id in job_ids
    }
    rows = {}
    for model in (EveCharacterIndustryJob, EveCorporationIndustryJob):
        for row in (
            model.objects.filter(
                installer_id__in=names,
                blueprint_type_id__in=wanted,
                activity_id__in=(
                    ESI_REACTIONS
                    if activity == ACTIVITY_REACTION
                    else (activity,)
                ),
                start_date__gte=since,
            )
            .exclude(status="cancelled")
            .values(
                "job_id",
                "installer_id",
                "blueprint_type_id",
                "runs",
                "status",
                "start_date",
                "end_date",
            )
        ):
            if row["job_id"] not in taken:
                rows[row["job_id"]] = row
    by_character: Dict[int, List[dict]] = defaultdict(list)
    counted = []
    for row in sorted(rows.values(), key=lambda row: row["start_date"]):
        # Later jobs of the same blueprint are for something else.
        if wanted[row["blueprint_type_id"]] > 0:
            wanted[row["blueprint_type_id"]] -= row["runs"]
            by_character[row["installer_id"]].append(row)
            counted.append(row)
    if any(left > 0 for left in wanted.values()):
        return None
    runs = [
        JobRun(
            character_id=character_id,
            character_name=names[character_id],
            jobs=len(some),
            started_at=min(row["start_date"] for row in some),
            ready_at=max(row["end_date"] for row in some),
        )
        for character_id, some in by_character.items()
    ]
    runs.sort(key=lambda run: run.ready_at, reverse=True)
    return Running(
        started_at=min(run.started_at for run in runs),
        ready_at=runs[0].ready_at,
        runs=runs,
        seen=True,
        job_ids=[row["job_id"] for row in counted],
        delivered=all(row["status"] == "delivered" for row in counted),
    )


def _expected_jobs(
    jobs: List[dict], able: List[Worker], started_at: datetime
) -> Running:
    """When the jobs are ready, from the characters' slots."""
    runs = [
        JobRun(
            character_id=share.worker.character_id,
            character_name=share.worker.name,
            jobs=share.job_count,
            started_at=started_at,
            ready_at=started_at + timedelta(seconds=share.seconds),
        )
        for share in share_jobs(jobs, able)
    ]
    runs.sort(key=lambda run: run.ready_at, reverse=True)
    return Running(started_at, runs[0].ready_at, runs)


def running_jobs(
    plan: SavedBuildPlan, able: Optional[Dict[str, List[Worker]]] = None
) -> Optional[Running]:
    """The current stage's jobs, or None while they aren't started."""
    stage = plan.work["stages"][plan.stage]
    if stage["kind"] not in JOB_STAGES:
        return None
    seen = _seen_jobs(plan, stage["jobs"])
    if seen is not None or plan.jobs_started_at is None:
        return seen
    able = able or workers(plan.user)
    return _expected_jobs(
        stage["jobs"], able[stage["kind"]], plan.jobs_started_at
    )


def seconds_left(
    plan: SavedBuildPlan,
    able: Dict[str, List[Worker]],
    running: Optional[Running],
) -> int:
    """Until everything is built, if each stage starts when the one before
    is ready."""
    left = 0
    for number, stage in enumerate(plan.work["stages"]):
        if number < plan.stage or stage["kind"] not in JOB_STAGES:
            continue
        if number == plan.stage and running is not None:
            wait = running.ready_at - timezone.now()
            left += max(0, round(wait.total_seconds()))
        else:
            left += stage_seconds(stage["jobs"], able[stage["kind"]])
    return left


# Moving on ------------------------------------------------------------------


def _with_jobs(plan: SavedBuildPlan, running: Running) -> List[int]:
    return sorted({*plan.job_ids, *running.job_ids})


def go_to_stage(plan: SavedBuildPlan, stage: int) -> None:
    if not 0 <= stage < len(plan.work["stages"]):
        raise PlanError("The plan has no such step")
    if stage != plan.stage:
        running = running_jobs(plan)
        if running is not None:
            plan.job_ids = _with_jobs(plan, running)
        plan.stage = stage
        _reset_jobs(plan)


def stop_jobs(plan: SavedBuildPlan) -> None:
    """The jobs weren't started after all."""
    _reset_jobs(plan)


def start_jobs(plan: SavedBuildPlan) -> None:
    """The pilot says that the stage's jobs are running."""
    if plan.work["stages"][plan.stage]["kind"] not in JOB_STAGES:
        raise PlanError("This step has no jobs to start")
    if plan.jobs_started_at is None:
        plan.jobs_started_at = timezone.now()
        plan.jobs_ready_at = running_jobs(plan).ready_at


def set_refiner(plan: SavedBuildPlan, character_id: int) -> None:
    """Someone else refines the ore that was bought."""
    picked = pick_refiner(plan.user, own_refiners(plan.user), character_id)
    if picked is None or picked.character.character_id != character_id:
        raise PlanError("They can't refine this. Pick someone else")
    plan.refiner = character_id


def follow_plans() -> int:
    """Notes jobs that were started, and tells pilots whose jobs are ready.
    Returns how many were told."""
    told = 0
    now = timezone.now()
    plans = (
        SavedBuildPlan.objects.filter(
            finished_at__isnull=True,
            pinged=False,
            user__is_active=True,
            stage_since__gte=now - FOLLOWED_FOR,
        ).select_related("user")
        # Jobs that fit two plans count for the one that waits longest.
        .order_by("stage_since", "pk")
    )
    for plan in plans.iterator():
        try:
            told += _follow(plan, now)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Could not follow build plan %s", plan.pk)
    return told


def _follow(plan: SavedBuildPlan, now: datetime) -> int:
    running = running_jobs(plan)
    if running is None:
        return 0
    ready = running.ready_at <= now
    # Only while the pilot hasn't moved on or started again meanwhile.
    noted = SavedBuildPlan.objects.filter(
        pk=plan.pk,
        stage=plan.stage,
        stage_since=plan.stage_since,
        jobs_started_at=plan.jobs_started_at,
        pinged=False,
    ).update(
        jobs_started_at=running.started_at,
        jobs_ready_at=running.ready_at,
        job_ids=_with_jobs(plan, running),
        pinged=ready,
    )
    if not noted or not ready or not plan.ping_on_discord:
        return 0
    # Nothing to tell someone who already collected them.
    return 0 if running.delivered else _tell(plan, running)


def _tell(plan: SavedBuildPlan, running: Running) -> int:
    stage = plan.work["stages"][plan.stage]
    sent = notify_user(
        plan.user,
        BUILD_PLAN_READY.key,
        {
            "plan_id": plan.pk,
            "title": plan_title(plan),
            "kind": stage["kind"],
        },
        idempotency_key=(
            f"{BUILD_PLAN_READY.key}:{plan.pk}:{plan.stage}:"
            # The same jobs are no news after a step forward and back.
            f"{running.ready_at:%Y%m%d%H%M%S}"
        ),
    )
    return bool(sent)


def plan_title(plan: SavedBuildPlan) -> str:
    """20 Sabre, or 20 Sabre and 2 more."""
    first, *others = plan.work["items"]
    title = f"{first['quantity']:,} {first['name']}"
    return f"{title} and {len(others)} more" if others else title


# One stage, for its page ----------------------------------------------------


def _refining(plan: SavedBuildPlan, stage: dict) -> dict:
    """Who refines, and what comes back."""
    facility = next(
        (row for row in list_facilities() if row.key == plan.location), None
    )
    own = own_refiners(plan.user)
    picked = pick_refiner(plan.user, own, plan.refiner)

    def rate(refiner: Refiner) -> Optional[float]:
        return refine_rate(facility, refiner) if facility else None

    def row(refining) -> dict:
        return {
            "character_id": refining.character.character_id,
            "character_name": refining.character.character_name,
            "refine_rate": rate(refining.refiner),
        }

    ore = {line["name"]: line["quantity"] for line in stage["ore"]}
    yielded = rate(picked.refiner if picked else Refiner())
    minerals = refined_output(ore, yielded) if yielded else {}
    ids = dict(
        EveType.objects.filter(name__in=minerals).values_list("name", "id")
    )
    is_helper = picked is not None and picked.character.user_id != plan.user_id
    return {
        "refiners": [row(refining) for refining in own],
        "refiner": row(picked) if picked else None,
        "is_helper": is_helper,
        "minerals": [
            {"type_id": ids.get(name), "name": name, "quantity": units}
            for name, units in sorted(
                minerals.items(), key=lambda pair: -pair[1]
            )
        ],
        # Someone with a lower yield than the plan counted on gets less.
        "short": [
            {
                "type_id": ids.get(name),
                "name": name,
                "quantity": units - minerals.get(name, 0),
            }
            for name, units in stage["needed"].items()
            if minerals and units > minerals.get(name, 0)
        ],
    }


def _market_key(item: dict) -> str:
    """Where a plan's item sells. Plans saved before pilots could pick Jita's
    buy orders only say in which system."""
    usual = JITA_SELL if item["sells_in"] == JITA else STAGING
    return item.get("market", usual)


def _selling(plan: SavedBuildPlan) -> List[dict]:
    """What each item sells for now."""
    types = EveType.objects.in_bulk(
        [item["type_id"] for item in plan.work["items"]]
    )
    rows = []
    for item in plan.work["items"]:
        market = pick_market(
            sell_markets(types[item["type_id"]]), _market_key(item)
        )
        rows.append(
            {
                "type_id": item["type_id"],
                "name": item["name"],
                "quantity": item["quantity"],
                "system_name": market.system_name,
                "unit_price_isk": market.unit_price_isk,
                "after_fees_isk": market.after_fees_isk(item["quantity"]),
            }
        )
    return rows


def _profit_now(plan: SavedBuildPlan, selling: List[dict]) -> dict:
    """The profit at today's prices; the cost is what the plan counted."""
    revenue = [row["after_fees_isk"] for row in selling]
    if None in revenue:
        return {}
    profit = sum(revenue) - plan.work["cost_isk"]
    return {
        "profit_isk": profit,
        "margin_percent": margin_percent(profit, sum(revenue)),
    }


def _shares(stage: dict, able: List[Worker]) -> List[dict]:
    return [
        {
            "character_id": share.worker.character_id,
            "character_name": share.worker.name,
            "job_count": share.job_count,
            "jobs": share.jobs,
        }
        for share in share_jobs(stage["jobs"], able)
    ]


def describe(plan: SavedBuildPlan) -> dict:
    """The plan as its card shows it, from what is stored."""
    stages = plan.work["stages"]
    return {
        "id": plan.pk,
        **{
            name: plan.work[name]
            for name in (
                "items",
                "system_name",
                "cost_isk",
                "profit_isk",
                "margin_percent",
            )
        },
        "stage": plan.stage,
        "stages": [
            {"kind": stage["kind"], "count": _count(stage)} for stage in stages
        ],
        "ready_at": plan.jobs_ready_at,
    }


def _count(stage: dict) -> int:
    """What the stage's heading counts."""
    if stage["kind"] == BUY:
        return len(stage["lines"])
    if stage["kind"] == REFINE:
        return len(stage["ore"])
    if "copies" in stage:
        return sum(row["copies"] for row in stage["copies"])
    return sum(row["jobs"] for row in stage.get("jobs", []))


def describe_stage(
    plan: SavedBuildPlan, number: Optional[int] = None
) -> Tuple[dict, dict]:
    """(the plan, one of its stages) with everything their page shows; the
    stage the plan is at by default."""
    number = plan.stage if number is None else number
    if not 0 <= number < len(plan.work["stages"]):
        raise PlanError("The plan has no such step")
    stage = plan.work["stages"][number]
    with stored_data():
        able = workers(plan.user)
        running = running_jobs(plan, able)
        shown = {**stage, "number": number}
        described = describe(plan)
        if stage["kind"] == REFINE:
            shown.update(_refining(plan, stage))
        elif stage["kind"] == SELL:
            shown["selling"] = _selling(plan)
            if number == plan.stage:
                described.update(_profit_now(plan, shown["selling"]))
        elif stage["kind"] in JOB_STAGES:
            shown["shares"] = _shares(stage, able[stage["kind"]])
        if running is not None and number == plan.stage:
            shown["running"] = running
    return (
        {
            **described,
            "ready_at": running.ready_at if running else None,
            "seconds_left": seconds_left(plan, able, running),
            "choice": {
                "items": plan.items,
                "build": plan.build,
                "buy": plan.buy,
                "location": plan.location,
                "refiner": plan.refiner,
            },
            "ping_on_discord": plan.ping_on_discord,
            "fees_percent": (
                BUY_ORDER_FEES_PERCENT
                if any(
                    _market_key(item) == JITA_BUY
                    for item in plan.work["items"]
                )
                else SELLING_FEES_PERCENT
            ),
        },
        shown,
    )
