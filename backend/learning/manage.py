"""Author-facing write endpoints under /api/learning/manage.

Backed by the learning.manage and skillsets.manage pilot features. Every
change writes an audit entry; Django admin stays as break-glass.
"""

import uuid

from django.contrib.auth.models import User
from django.db import transaction
from django.utils.text import slugify
from eveuniverse.models import EveType
from ninja import Router

from app.errors import ErrorResponse
from audit.helpers import record_audit
from authentication import AuthBearer
from eveonline.models import EveCharacter, EveSkillset
from groups.helpers.feature_access import require_feature
from learning import skill_plans
from learning.skill_plan_schemas import (
    ManageDoctrineSkillPlansRequest,
    ManageFittingSkillPlanRequest,
    ManageSkillImportError,
    ManageSkillImportPreview,
    ManageSkillImportRequest,
    ManageSkillPlanLinkRequest,
)
from learning.manage_schemas import (
    ManageAwardRequest,
    ManageAwardResponse,
    ManageCertificateOrderRequest,
    ManageCertificateRequest,
    ManageCertificateSchema,
    ManageLearningRequest,
    ManageLearningSchema,
    ManageOnboardingSchema,
    ManageSkillLine,
    ManageSkillPlanLink,
    ManageSkillSearchResult,
    ManageSkillsetRequest,
    ManageSkillsetSchema,
)
from learning.models import (
    Certificate,
    CertificateLearning,
    ContentKind,
    Learning,
    Persona,
    SkillPlanLink,
    UserCertificateAward,
)
from fittings.models import EveDoctrine, EveFitting
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)

FEATURE_LEARNING = "learning.manage"
FEATURE_SKILLSETS = "skillsets.manage"
SKILL_CATEGORY_ID = 16
SKILLSET_NAME_MAX = 255
LEVEL_POINTS = skill_plans.LEVEL_POINTS

router = Router(tags=["Learning Center management"], auth=AuthBearer())


def _error(detail: str, status: int = 400):
    return status, ErrorResponse(detail=detail)


# --- Guides (Learning) -----------------------------------------------------


def _certificate_steps() -> dict[int, list[tuple[Certificate, int]]]:
    """Learning id -> [(certificate, 1-based step)], certificates in
    their own order. One query."""
    steps: dict[int, list[tuple[Certificate, int]]] = {}
    links = CertificateLearning.objects.select_related("certificate").order_by(
        "certificate__sort_order", "certificate__title", "order", "id"
    )
    positions: dict[int, int] = {}
    for link in links:
        positions[link.certificate_id] = (
            positions.get(link.certificate_id, 0) + 1
        )
        steps.setdefault(link.learning_id, []).append(
            (link.certificate, positions[link.certificate_id])
        )
    return steps


def _guide_schema(
    item: Learning,
    steps: dict[int, list[tuple[Certificate, int]]] | None = None,
) -> ManageLearningSchema:
    if steps is None:
        steps = _certificate_steps()
    memberships = steps.get(item.pk, [])
    first = memberships[0] if memberships else None
    return ManageLearningSchema(
        certificate_slug=first[0].slug if first else "",
        certificate_title=first[0].title if first else "",
        certificate_step=first[1] if first else None,
        certificate_count=len(memberships),
        id=item.pk,
        slug=item.slug,
        title=item.title,
        summary=item.summary,
        url=item.url,
        content_kind=item.content_kind,
        thumbnail_url=item.thumbnail_url,
        estimated_minutes=item.estimated_minutes,
        published=item.published,
    )


def _validate_guide(payload: ManageLearningRequest) -> str | None:
    if not payload.title.strip():
        return "Title is required."
    if not payload.url.strip():
        return "URL is required."
    if not payload.slug or slugify(payload.slug) != payload.slug:
        return "Slug must be lowercase letters, numbers and dashes."
    if payload.content_kind not in ContentKind.values:
        return "Unknown content kind."
    if payload.content_kind == ContentKind.MENTOR_CLASS:
        return "Mentor classes are made in the mentor class editor."
    return None


def _apply_guide(item: Learning, payload: ManageLearningRequest) -> None:
    item.slug = payload.slug
    item.title = payload.title.strip()
    item.summary = payload.summary
    item.url = payload.url.strip()
    item.content_kind = payload.content_kind
    item.thumbnail_url = payload.thumbnail_url
    item.estimated_minutes = payload.estimated_minutes
    item.published = payload.published
    item.save()


@router.get(
    "guides",
    response={200: list[ManageLearningSchema], 403: dict},
    summary="List every learning guide, published or not.",
)
def list_guides(request):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    steps = _certificate_steps()
    return [_guide_schema(i, steps) for i in Learning.objects.all()]


@router.post(
    "guides",
    response={200: ManageLearningSchema, 400: ErrorResponse, 403: dict},
    summary="Create a learning guide.",
)
def create_guide(request, payload: ManageLearningRequest):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    if message := _validate_guide(payload):
        return _error(message)
    if Learning.objects.filter(slug=payload.slug).exists():
        return _error("That slug is taken.")
    item = Learning()
    _apply_guide(item, payload)
    record_audit(request.user, f"Created learning guide {item.slug}")
    return _guide_schema(item)


@router.put(
    "guides/{slug}",
    response={
        200: ManageLearningSchema,
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Edit a learning guide.",
)
def update_guide(request, slug: str, payload: ManageLearningRequest):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    item = Learning.objects.filter(slug=slug).first()
    if item is None:
        return _error("Guide not found.", 404)
    if item.content_kind == ContentKind.MENTOR_CLASS:
        # The mentor class owns this row (title, URL, published) and
        # rewrites it on every save.
        return _error("Edit this in the mentor class editor.")
    if message := _validate_guide(payload):
        return _error(message)
    if (
        payload.slug != slug
        and Learning.objects.filter(slug=payload.slug).exists()
    ):
        return _error("That slug is taken.")
    _apply_guide(item, payload)
    record_audit(request.user, f"Edited learning guide {item.slug}")
    return _guide_schema(item)


# --- Certificates ----------------------------------------------------------


def _certificate_schema(cert: Certificate) -> ManageCertificateSchema:
    return ManageCertificateSchema(
        id=cert.pk,
        slug=cert.slug,
        title=cert.title,
        summary=cert.summary,
        published=cert.published,
        sort_order=cert.sort_order,
        personas=list(cert.personas or []),
        learning_slugs=[
            link.learning.slug
            for link in cert.certificate_learnings.select_related("learning")
        ],
        award_count=cert.awards.count(),
    )


def _validate_certificate(payload: ManageCertificateRequest) -> str | None:
    if not payload.title.strip():
        return "Title is required."
    if not payload.slug or slugify(payload.slug) != payload.slug:
        return "Slug must be lowercase letters, numbers and dashes."
    if any(p not in Persona.values for p in payload.personas):
        return "Unknown persona."
    known = set(
        Learning.objects.filter(slug__in=payload.learning_slugs).values_list(
            "slug", flat=True
        )
    )
    if missing := [s for s in payload.learning_slugs if s not in known]:
        return f"Unknown guide: {missing[0]}."
    if len(set(payload.learning_slugs)) != len(payload.learning_slugs):
        return "A guide is listed twice."
    if payload.published and not payload.learning_slugs:
        # Pilots would see a certificate they can never finish (#3458).
        return "Add at least one guide before publishing."
    return None


@transaction.atomic
def _apply_certificate(
    cert: Certificate, payload: ManageCertificateRequest
) -> None:
    cert.slug = payload.slug
    cert.title = payload.title.strip()
    cert.summary = payload.summary
    cert.published = payload.published
    cert.sort_order = payload.sort_order
    cert.personas = list(payload.personas)
    cert.save()
    cert.certificate_learnings.all().delete()
    by_slug = {
        i.slug: i
        for i in Learning.objects.filter(slug__in=payload.learning_slugs)
    }
    CertificateLearning.objects.bulk_create(
        CertificateLearning(
            certificate=cert, learning=by_slug[slug], order=index
        )
        for index, slug in enumerate(payload.learning_slugs)
    )


@router.get(
    "certificates",
    response={200: list[ManageCertificateSchema], 403: dict},
    summary="List every certificate, published or not.",
)
def list_certificates(request):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    return [_certificate_schema(c) for c in Certificate.objects.all()]


@router.post(
    "certificates",
    response={200: ManageCertificateSchema, 400: ErrorResponse, 403: dict},
    summary="Create a certificate.",
)
def create_certificate(request, payload: ManageCertificateRequest):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    if message := _validate_certificate(payload):
        return _error(message)
    if Certificate.objects.filter(slug=payload.slug).exists():
        return _error("That slug is taken.")
    cert = Certificate()
    _apply_certificate(cert, payload)
    record_audit(request.user, f"Created certificate {cert.slug}")
    return _certificate_schema(cert)


@router.post(
    "certificates/order",
    response={
        200: list[ManageCertificateSchema],
        400: ErrorResponse,
        403: dict,
    },
    summary="Put certificates in this order (the slugs, first to last).",
)
def order_certificates(request, payload: ManageCertificateOrderRequest):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    by_slug = {c.slug: c for c in Certificate.objects.all()}
    if len(set(payload.slugs)) != len(payload.slugs):
        return _error("A certificate is listed twice.")
    if missing := [s for s in payload.slugs if s not in by_slug]:
        return _error(f"Certificate not found: {missing[0]}.")
    # Certificates left out keep their relative order after the listed ones.
    rest = [c for c in by_slug.values() if c.slug not in payload.slugs]
    ordered = [by_slug[s] for s in payload.slugs] + sorted(
        rest, key=lambda c: (c.sort_order, c.title)
    )
    changed = []
    for index, cert in enumerate(ordered, start=1):
        if cert.sort_order != index:
            cert.sort_order = index
            changed.append(cert)
    if changed:
        Certificate.objects.bulk_update(changed, ["sort_order"])
        record_audit(
            request.user,
            "Reordered certificates: " + ", ".join(c.slug for c in ordered),
        )
    return [_certificate_schema(c) for c in Certificate.objects.all()]


@router.put(
    "certificates/{slug}",
    response={
        200: ManageCertificateSchema,
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Edit a certificate and its ordered guides.",
)
def update_certificate(request, slug: str, payload: ManageCertificateRequest):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    cert = Certificate.objects.filter(slug=slug).first()
    if cert is None:
        return _error("Certificate not found.", 404)
    if message := _validate_certificate(payload):
        return _error(message)
    if (
        payload.slug != slug
        and Certificate.objects.filter(slug=payload.slug).exists()
    ):
        return _error("That slug is taken.")
    _apply_certificate(cert, payload)
    record_audit(request.user, f"Edited certificate {cert.slug}")
    return _certificate_schema(cert)


def _award_user(payload: ManageAwardRequest):
    """The pilot by character name; the username only for older callers."""
    name = payload.character_name.strip()
    if name:
        character = (
            EveCharacter.objects.filter(
                character_name__iexact=name, user__isnull=False
            )
            .select_related("user")
            .first()
        )
        return character.user if character else None
    username = payload.username.strip()
    if not username:
        return None
    return User.objects.filter(username__iexact=username).first()


def _change_award(request, payload: ManageAwardRequest, *, award: bool):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    reason = payload.reason.strip()
    if not reason:
        return _error("A reason is required.")
    user = _award_user(payload)
    if user is None:
        return _error("No pilot has a character by that name.", 404)
    cert = Certificate.objects.filter(slug=payload.certificate_slug).first()
    if cert is None:
        return _error("Certificate not found.", 404)
    if award:
        UserCertificateAward.objects.get_or_create(user=user, certificate=cert)
        verb = "Awarded"
    else:
        deleted, _ = UserCertificateAward.objects.filter(
            user=user, certificate=cert
        ).delete()
        if not deleted:
            return _error("They don't have this certificate.")
        verb = "Revoked"
    record_audit(
        request.user,
        f"{verb} certificate {cert.slug} "
        f"{'to' if award else 'from'} {user.username}: {reason}",
    )
    return ManageAwardResponse(
        username=user.username, certificate_slug=cert.slug, awarded=award
    )


@router.post(
    "awards",
    response={
        200: ManageAwardResponse,
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Award a certificate by hand, with a reason.",
)
def award_certificate(request, payload: ManageAwardRequest):
    return _change_award(request, payload, award=True)


@router.post(
    "awards/revoke",
    response={
        200: ManageAwardResponse,
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Revoke a certificate by hand, with a reason.",
)
def revoke_certificate(request, payload: ManageAwardRequest):
    return _change_award(request, payload, award=False)


# --- Onboarding programs ---------------------------------------------------


def _onboarding_schema(program: OnboardingProgram) -> ManageOnboardingSchema:
    return ManageOnboardingSchema(
        program_type=program.program_type,
        label=OnboardingProgramType(program.program_type).label,
        version=str(program.version),
        acknowledgments=UserOnboardingAcknowledgment.objects.filter(
            program=program, acknowledged_version=program.version
        ).count(),
    )


@router.get(
    "onboarding",
    response={200: list[ManageOnboardingSchema], 403: dict},
    summary="List onboarding programs with their current version.",
)
def list_onboarding(request):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    programs = []
    for value in OnboardingProgramType.values:
        program, _ = OnboardingProgram.objects.get_or_create(
            program_type=value
        )
        programs.append(_onboarding_schema(program))
    return programs


@router.post(
    "onboarding/{program_type}/version",
    response={200: ManageOnboardingSchema, 403: dict, 404: ErrorResponse},
    summary="Bump a program's version so every pilot acknowledges it again.",
)
def bump_onboarding(request, program_type: str):
    if denied := require_feature(request.user, FEATURE_LEARNING):
        return denied
    if program_type not in OnboardingProgramType.values:
        return _error("Program not found.", 404)
    program, _ = OnboardingProgram.objects.get_or_create(
        program_type=program_type
    )
    program.version = uuid.uuid4()
    program.save(update_fields=["version"])
    record_audit(
        request.user, f"Bumped onboarding program {program_type} version"
    )
    return _onboarding_schema(program)


# --- Skillsets -------------------------------------------------------------


def _parse_skills(text: str) -> list[ManageSkillLine]:
    lines = []
    for raw in (text or "").split("\n"):
        name, _, level = raw.strip().rpartition(" ")
        if name and level.isdigit():
            lines.append(ManageSkillLine(name=name, level=int(level)))
    return lines


def _link_schema(link: SkillPlanLink) -> ManageSkillPlanLink:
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


def _skillset_schema(
    skillset: EveSkillset,
    links: list[SkillPlanLink] | None = None,
) -> ManageSkillsetSchema:
    if links is None:
        links = list(skill_plans.links_for_plan([skillset.pk]))
    return ManageSkillsetSchema(
        id=skillset.pk,
        name=skillset.name,
        total_skill_points=skillset.total_skill_points,
        skills=_parse_skills(skillset.skills),
        active=skillset.is_active,
        links=[_link_schema(link) for link in links],
    )


def _skill_points(lines: list[ManageSkillLine]) -> int:
    return skill_plans.skill_points(
        [(line.name, line.level) for line in lines]
    )


def _validate_skillset(payload: ManageSkillsetRequest) -> str | None:
    if not payload.name.strip():
        return "Name is required."
    if len(payload.name.strip()) > SKILLSET_NAME_MAX:
        return f"Name is at most {SKILLSET_NAME_MAX} characters."
    if not payload.skills:
        return "Pick at least one skill."
    if any(line.level not in LEVEL_POINTS for line in payload.skills):
        return "Skill levels run from 1 to 5."
    names = [line.name for line in payload.skills]
    if len(set(names)) != len(names):
        return "A skill is listed twice."
    known = set(
        EveType.objects.filter(
            eve_group__eve_category_id=SKILL_CATEGORY_ID, name__in=names
        ).values_list("name", flat=True)
    )
    if missing := [n for n in names if n not in known]:
        return f"Unknown skill: {missing[0]}."
    return None


def _apply_skillset(skillset: EveSkillset, payload: ManageSkillsetRequest):
    skillset.name = payload.name.strip()
    skillset.skills = "\n".join(
        f"{line.name} {line.level}" for line in payload.skills
    )
    skillset.total_skill_points = (
        payload.total_skill_points
        if payload.total_skill_points is not None
        else _skill_points(payload.skills)
    )
    if payload.active is not None:
        skillset.is_active = payload.active
    skillset.save()


@router.get(
    "skillsets",
    response={200: list[ManageSkillsetSchema], 403: dict},
    summary="List skillsets with their skills and levels.",
)
def list_skillsets(request):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    by_plan: dict[int, list[SkillPlanLink]] = {}
    for link in skill_plans.links_for_plan():
        by_plan.setdefault(link.plan_id, []).append(link)
    return [
        _skillset_schema(s, by_plan.get(s.pk, []))
        for s in EveSkillset.objects.order_by("name")
    ]


@router.get(
    "skillsets/skill-search",
    response={200: list[ManageSkillSearchResult], 403: dict},
    summary="Typeahead over skill names.",
)
def search_skills(request, q: str = ""):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    q = q.strip()
    if len(q) < 2:
        return []
    names = (
        EveType.objects.filter(
            eve_group__eve_category_id=SKILL_CATEGORY_ID,
            published=True,
            name__icontains=q,
        )
        .order_by("name")
        .values_list("name", flat=True)[:15]
    )
    return [ManageSkillSearchResult(name=n) for n in names]


@router.post(
    "skillsets",
    response={200: ManageSkillsetSchema, 400: ErrorResponse, 403: dict},
    summary="Create a skillset.",
)
def create_skillset(request, payload: ManageSkillsetRequest):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    if message := _validate_skillset(payload):
        return _error(message)
    skillset = EveSkillset()
    _apply_skillset(skillset, payload)
    record_audit(request.user, f"Created skillset {skillset.name}")
    return _skillset_schema(skillset)


@router.post(
    "skillsets/import-preview",
    response={200: ManageSkillImportPreview, 403: dict},
    summary="Read EVE skill plan text and preview it, saving nothing.",
)
def import_skillset_preview(request, payload: ManageSkillImportRequest):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    result = skill_plans.parse_plan_text(payload.text)
    return ManageSkillImportPreview(
        skills=[
            ManageSkillLine(name=name, level=level)
            for name, level in result.skills
        ],
        errors=[
            ManageSkillImportError(line=line, text=text, reason=reason)
            for line, text, reason in result.errors
        ],
        warnings=list(dict.fromkeys(result.warnings)),
        total_skill_points=skill_plans.skill_points(result.skills),
    )


@router.put(
    "skillsets/{skillset_id}",
    response={
        200: ManageSkillsetSchema,
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Edit a skillset.",
)
def update_skillset(request, skillset_id: int, payload: ManageSkillsetRequest):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    skillset = EveSkillset.objects.filter(pk=skillset_id).first()
    if skillset is None:
        return _error("Skillset not found.", 404)
    if message := _validate_skillset(payload):
        return _error(message)
    was_active = skillset.is_active
    _apply_skillset(skillset, payload)
    record_audit(request.user, f"Edited skillset {skillset.name}")
    if skillset.is_active != was_active:
        record_audit(
            request.user,
            f"{'Restored' if skillset.is_active else 'Retired'} skillset "
            f"{skillset.name}",
        )
    return _skillset_schema(skillset)


@router.delete(
    "skillsets/{skillset_id}",
    response={
        200: ManageSkillsetSchema,
        403: dict,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    summary="Delete a skillset that no doctrine or fitting links to.",
)
def delete_skillset(request, skillset_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    skillset = EveSkillset.objects.filter(pk=skillset_id).first()
    if skillset is None:
        return _error("Skillset not found.", 404)
    with transaction.atomic():
        if linked := skill_plans.live_links_blocking_delete(skillset):
            return _error(
                "This plan is still linked to: " + ", ".join(linked) + ".",
                409,
            )
        # Links left behind by removed doctrines and fittings would block
        # the delete (the plan is protected); they point at nothing live.
        SkillPlanLink.objects.filter(plan=skillset).delete()
        schema = _skillset_schema(skillset, [])
        name = skillset.name
        skillset.delete()
    record_audit(request.user, f"Deleted skillset {name}")
    return schema


# --- Skill plan links ------------------------------------------------------


def _plan_for_link(plan_id: int):
    plan = EveSkillset.objects.filter(pk=plan_id).first()
    if plan is None:
        return None, _error("Skillset not found.", 404)
    if not plan.is_active:
        return None, _error("A retired skillset can't be linked.")
    return plan, None


@transaction.atomic
def _put_link(user, plan, kind, *, doctrine=None, fitting=None):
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
    )
    return link


def _drop_link(user, link: SkillPlanLink) -> None:
    target = link.doctrine or link.fitting
    record_audit(
        user,
        f"Unlinked skillset {link.plan.name} from {target.name} "
        f"({link.kind})",
    )
    link.delete()


@router.post(
    "skillsets/{skillset_id}/links",
    response={
        200: ManageSkillPlanLink,
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Link a skillset to a doctrine (required or recommended) or "
    "to a fitting.",
)
def link_skillset(
    request, skillset_id: int, payload: ManageSkillPlanLinkRequest
):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    if (payload.doctrine_id is None) == (payload.fitting_id is None):
        return _error("Give a doctrine or a fitting, not both.")
    plan, failure = _plan_for_link(skillset_id)
    if failure:
        return failure
    if payload.doctrine_id is not None:
        doctrine = EveDoctrine.objects.filter(pk=payload.doctrine_id).first()
        if doctrine is None:
            return _error("Doctrine not found.", 404)
        other = (
            SkillPlanLink.KIND_RECOMMENDED
            if payload.kind == SkillPlanLink.KIND_REQUIRED
            else SkillPlanLink.KIND_REQUIRED
        )
        if SkillPlanLink.objects.filter(
            doctrine=doctrine, kind=other, plan=plan
        ).exists():
            return _error("A doctrine can't use one plan for both slots.")
        link = _put_link(request.user, plan, payload.kind, doctrine=doctrine)
    else:
        fitting = EveFitting.objects.filter(pk=payload.fitting_id).first()
        if fitting is None:
            return _error("Fitting not found.", 404)
        link = _put_link(request.user, plan, payload.kind, fitting=fitting)
    return _link_schema(link)


@router.delete(
    "skillsets/{skillset_id}/links/{link_id}",
    response={200: ManageSkillPlanLink, 403: dict, 404: ErrorResponse},
    summary="Remove one link from a skillset.",
)
def unlink_skillset(request, skillset_id: int, link_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    link = (
        SkillPlanLink.objects.filter(pk=link_id, plan_id=skillset_id)
        .select_related("plan", "doctrine", "fitting")
        .first()
    )
    if link is None:
        return _error("Link not found.", 404)
    schema = _link_schema(link)
    _drop_link(request.user, link)
    return schema


@router.get(
    "doctrines/{doctrine_id}/skill-plans",
    response={200: list[ManageSkillPlanLink], 403: dict, 404: ErrorResponse},
    summary="A doctrine's required and recommended skill plans.",
)
def get_doctrine_skill_plans(request, doctrine_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    if not EveDoctrine.objects.filter(pk=doctrine_id).exists():
        return _error("Doctrine not found.", 404)
    links = SkillPlanLink.objects.filter(
        doctrine_id=doctrine_id
    ).select_related("plan", "doctrine")
    return [_link_schema(link) for link in links.order_by("kind")]


@router.put(
    "doctrines/{doctrine_id}/skill-plans",
    response={
        200: list[ManageSkillPlanLink],
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Set a doctrine's required and recommended skill plans.",
)
def set_doctrine_skill_plans(
    request, doctrine_id: int, payload: ManageDoctrineSkillPlansRequest
):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
    if doctrine is None:
        return _error("Doctrine not found.", 404)
    wanted = {
        SkillPlanLink.KIND_REQUIRED: payload.required_plan_id,
        SkillPlanLink.KIND_RECOMMENDED: payload.recommended_plan_id,
    }
    if (
        payload.required_plan_id is not None
        and payload.required_plan_id == payload.recommended_plan_id
    ):
        return _error("A doctrine can't use one plan for both slots.")
    plans = {}
    for kind, plan_id in wanted.items():
        if plan_id is None:
            continue
        existing = SkillPlanLink.objects.filter(
            doctrine=doctrine, kind=kind, plan_id=plan_id
        ).exists()
        plan = EveSkillset.objects.filter(pk=plan_id).first()
        if plan is None:
            return _error("Skillset not found.", 404)
        # Keeping a plan that has since been retired is allowed; picking one
        # newly is not.
        if not plan.is_active and not existing:
            return _error("A retired skillset can't be linked.")
        plans[kind] = plan
    with transaction.atomic():
        for kind, plan_id in wanted.items():
            current = SkillPlanLink.objects.filter(
                doctrine=doctrine, kind=kind
            ).select_related("plan", "doctrine")
            if plan_id is None:
                for link in current:
                    _drop_link(request.user, link)
            elif not current.filter(plan_id=plan_id).exists():
                _put_link(request.user, plans[kind], kind, doctrine=doctrine)
    links = SkillPlanLink.objects.filter(doctrine=doctrine).select_related(
        "plan", "doctrine"
    )
    return [_link_schema(link) for link in links.order_by("kind")]


@router.get(
    "fittings/{fitting_id}/skill-plan",
    response={200: list[ManageSkillPlanLink], 403: dict, 404: ErrorResponse},
    summary="A fitting's skill plan link, if it has one.",
)
def get_fitting_skill_plan(request, fitting_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    if not EveFitting.objects.filter(pk=fitting_id).exists():
        return _error("Fitting not found.", 404)
    links = SkillPlanLink.objects.filter(fitting_id=fitting_id).select_related(
        "plan", "fitting"
    )
    return [_link_schema(link) for link in links]


@router.put(
    "fittings/{fitting_id}/skill-plan",
    response={
        200: list[ManageSkillPlanLink],
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
    summary="Set (or clear, with a null plan) a fitting's skill plan.",
)
def set_fitting_skill_plan(
    request, fitting_id: int, payload: ManageFittingSkillPlanRequest
):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return _error("Fitting not found.", 404)
    current = SkillPlanLink.objects.filter(fitting=fitting).select_related(
        "plan", "fitting"
    )
    with transaction.atomic():
        if payload.plan_id is None:
            for link in current:
                _drop_link(request.user, link)
        elif not current.filter(plan_id=payload.plan_id).exists():
            plan, failure = _plan_for_link(payload.plan_id)
            if failure:
                return failure
            _put_link(
                request.user,
                plan,
                SkillPlanLink.KIND_REQUIRED,
                fitting=fitting,
            )
    links = SkillPlanLink.objects.filter(fitting=fitting).select_related(
        "plan", "fitting"
    )
    return [_link_schema(link) for link in links]
