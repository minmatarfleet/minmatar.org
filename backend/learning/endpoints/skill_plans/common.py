"""Shared helpers for the skill plan endpoints and the skillset manage views."""

from django.db import transaction

from app.errors import ErrorResponse
from audit.helpers import record_audit
from eveonline.models import EveSkillset
from learning import skill_plans
from learning.manage_schemas import (
    ManageSkillLine,
    ManageSkillPlanLink,
    ManageSkillsetSchema,
)
from learning.models import SkillPlanLink

FEATURE_SKILLSETS = "skillsets.manage"


def error(detail: str, status: int = 400):
    return status, ErrorResponse(detail=detail)


def parse_skills(text: str) -> list[ManageSkillLine]:
    lines = []
    for raw in (text or "").split("\n"):
        name, _, level = raw.strip().rpartition(" ")
        if name and level.isdigit():
            lines.append(ManageSkillLine(name=name, level=int(level)))
    return lines


def link_schema(link: SkillPlanLink) -> ManageSkillPlanLink:
    return ManageSkillPlanLink(
        id=link.pk,
        plan_id=link.plan_id,
        plan_name=link.plan.name,
        kind=link.kind,
        doctrine_id=link.doctrine_id,
        doctrine_name=link.doctrine.name if link.doctrine_id else "",
        fitting_id=link.fitting_id,
        fitting_name=link.fitting.name if link.fitting_id else "",
    )


def skillset_schema(
    skillset: EveSkillset,
    links: list[SkillPlanLink] | None = None,
) -> ManageSkillsetSchema:
    if links is None:
        links = list(skill_plans.links_for_plan([skillset.pk]))
    return ManageSkillsetSchema(
        id=skillset.pk,
        name=skillset.name,
        total_skill_points=skillset.total_skill_points,
        skills=parse_skills(skillset.skills),
        active=skillset.is_active,
        links=[link_schema(link) for link in links],
    )


def plan_for_link(plan_id: int):
    plan = EveSkillset.objects.filter(pk=plan_id).first()
    if plan is None:
        return None, error("Skillset not found.", 404)
    if not plan.is_active:
        return None, error("A retired skillset can't be linked.")
    return plan, None


@transaction.atomic
def put_link(user, plan, kind, *, doctrine=None, fitting=None):
    target = {"doctrine": doctrine} if doctrine else {"fitting": fitting}
    if doctrine is None:
        kind = SkillPlanLink.KIND_REQUIRED
    link = SkillPlanLink.objects.filter(
        **target, **({"kind": kind} if doctrine else {})
    ).first()
    if link is None:
        link = SkillPlanLink(**target, kind=kind)
    link.plan = plan
    link.created_by = user
    link.save()
    where = doctrine.name if doctrine else fitting.name
    record_audit(
        user,
        f"Linked skillset {plan.name} to "
        f"{'doctrine' if doctrine else 'fitting'} {where} ({kind})",
        screen="skillsets",
    )
    return link


def drop_link(user, link: SkillPlanLink) -> None:
    target = link.doctrine or link.fitting
    record_audit(
        user,
        f"Unlinked skillset {link.plan.name} from {target.name} "
        f"({link.kind})",
        screen="skillsets",
    )
    link.delete()
