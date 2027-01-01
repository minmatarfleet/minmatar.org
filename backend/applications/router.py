import logging
from datetime import datetime
from typing import List, Literal, Optional

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from ninja import Router
from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.helpers import flag_pilot
from dual_citizens.models import DualCitizenFlag
from eveonline.helpers.corporations.applications import (
    can_review_corporation_applications,
)
from eveonline.helpers.characters.identity import primary_character_for_user
from eveonline.models import EveCorporation
from recruitment.link_results import outreach_for_code

from exits.endpoints.schemas import FlaggedApplicantResponse
from exits.tasks import alert_application
from exits.helpers.acceptance import (
    flagged_response,
    flags_blocking,
    record_acceptance,
)
from .applicants import applicant_characters
from .endpoints import router as endpoints_router
from .l3arn import (
    is_l3arn_corporation,
    validate_application_description,
    validate_l3arn_application_description,
)
from .models import (
    EveCorporationApplication,
    corporation_name_for_application,
    open_application_detail,
    open_application_for_user,
)
from .prime_time import apply_application_prime_time
from .requirements.services import (
    apply_blockers,
    blocked_detail,
    refresh_stale_skills,
)
from .requirements_router import router as requirements_router
from .tasks import notify_application_transferred_task
from .viewer import RECRUITING_CORPORATION_TYPES, takes_applications

router = Router(tags=["Applications"])
router.add_router("", requirements_router)
router.add_router("", endpoints_router)
logger = logging.getLogger(__name__)


class CorporationApplicationResponse(BaseModel):
    status: str
    application_id: int
    user_id: int
    corporation_id: int


class CorporationApplicationListResponse(CorporationApplicationResponse):
    # The records page shows when each application was made and decided.
    created_at: datetime
    updated_at: datetime


class CorporationApplicationCharacterResponse(BaseModel):
    character_id: int
    character_name: str


class CorporationApplicationDetailResponse(CorporationApplicationResponse):
    description: str
    created_at: datetime
    updated_at: datetime
    characters: List[CorporationApplicationCharacterResponse]
    discord_thread: Optional[int]
    # Reviewers only: None for the applicant (#3539).
    rejection_reason: Optional[str] = None
    rejection_note: Optional[str] = None


RejectionReason = Literal[
    tuple(
        code for code, _ in EveCorporationApplication.REJECTION_REASON_CHOICES
    )
]


class RejectCorporationApplicationRequest(BaseModel):
    """Why the reviewer rejected it. Stored for reviewers only: the
    applicant's Discord notice and own view never show it."""

    reason: RejectionReason
    note: str = Field(
        default="",
        max_length=EveCorporationApplication.REJECTION_NOTE_MAX_LENGTH,
    )


class CorporationApplicationRequest(BaseModel):
    description: str
    # Apply although a required rule isn't met (the recruiter is warned).
    override_requirements: bool = False
    # The code of the recruitment link they came through (/go/<code>/quiz).
    via: str = ""
    # "Yes, I also fly in another group": their account page then asks for
    # that character (docs/dual-citizens.md).
    dual_citizen: bool = False


class TransferCorporationApplicationRequest(BaseModel):
    corporation_id: int


class OpenCorporationApplicationResponse(BaseModel):
    application_id: int
    corporation_id: int
    corporation_name: str
    status: str


@router.get(
    "/me/open",
    summary="The caller's open corporation application, if any",
    auth=AuthBearer(),
    response={200: OpenCorporationApplicationResponse, 204: None},
)
def get_my_open_corporation_application(request):
    application = open_application_for_user(request.user)
    if application is None:
        return 204, None
    return {
        "application_id": application.id,
        "corporation_id": application.corporation_id,
        "corporation_name": corporation_name_for_application(application),
        "status": application.status,
    }


def _locked_application(corporation_id: int, application_id: int):
    """The application row, locked until the transaction ends, so two
    reviewers can't both decide it (#3453). Call inside atomic()."""
    return (
        EveCorporationApplication.objects.select_for_update()
        .filter(corporation_id=corporation_id, id=application_id)
        .first()
    )


def _own_application(user, application) -> tuple | None:
    """Nobody decides their own application; superusers can, to fix one."""
    if application.user_id == user.id and not user.is_superuser:
        return 403, {"detail": "Someone else has to review your application."}
    return None


@router.get(
    "/corporations/{corporation_id}/applications",
    summary="Get corporation applications",
    auth=AuthBearer(),
    response={
        200: List[CorporationApplicationListResponse],
        403: ErrorResponse,
    },
)
def get_corporation_applications(request, corporation_id: int):
    # One query: reading application.user.id per row cost a query per
    # application, and the corporation page waits on this list.
    # The corporation page also uses this list to find the caller's own
    # application, so a non-reviewer still receives their rows.
    applications = EveCorporationApplication.objects.filter(
        corporation_id=corporation_id
    )
    if not can_review_corporation_applications(request.user, corporation_id):
        applications = applications.filter(user_id=request.user.id)
    applications = applications.values_list(
        "id", "status", "user_id", "corporation_id", "created_at", "updated_at"
    )
    return [
        {
            "status": status,
            "user_id": user_id,
            "corporation_id": corp_id,
            "application_id": application_id,
            "created_at": created_at,
            "updated_at": updated_at,
        }
        for (
            application_id,
            status,
            user_id,
            corp_id,
            created_at,
            updated_at,
        ) in applications
    ]


def _application_refusal(
    user, corporation: EveCorporation, payload: CorporationApplicationRequest
) -> str | None:
    """Why this application can't be made, or None. The website stops each
    case before it posts; the API refuses them too (#3453)."""
    if not takes_applications(corporation):
        return "This corporation is not taking applications."
    if primary_character_for_user(user) is None:
        return "Add a character and set your main before applying."
    if not payload.description.strip():
        return "Write a few words about yourself before applying."
    # Every description is posted to Discord, questionnaire or not.
    if is_l3arn_corporation(corporation):
        return validate_l3arn_application_description(payload.description)
    return validate_application_description(payload.description)


@router.post(
    "/corporations/{corporation_id}/applications",
    summary="Create a corporation application",
    auth=AuthBearer(),
    response={
        200: CorporationApplicationResponse,
        400: ErrorResponse,
        404: ErrorResponse,
    },
)
def create_corporation_application(
    request, corporation_id: int, payload: CorporationApplicationRequest
):
    corporation = EveCorporation.objects.filter(
        corporation_id=corporation_id
    ).first()
    if not corporation:
        return 404, {"detail": "Corporation not found."}

    refusal = _application_refusal(request.user, corporation, payload)
    if refusal:
        return 400, {"detail": refusal}

    # A corp with required rules only takes applicants who meet them,
    # unless they choose to apply anyway; the recruiter then sees the unmet
    # rules on the application and in its Discord thread. Rules we can't
    # check yet never block.
    blockers = apply_blockers(corporation, request.user.id)
    if blockers:
        refresh_stale_skills(request.user.id)
        if not payload.override_requirements:
            return 400, {"detail": blocked_detail(blockers)}

    with transaction.atomic():
        User.objects.select_for_update().get(pk=request.user.id)
        existing = open_application_for_user(request.user)
        if existing:
            return 400, {"detail": open_application_detail(existing)}

        application = EveCorporationApplication.objects.create(
            corporation_id=corporation_id,
            user_id=request.user.id,
            description=payload.description,
            outreach=outreach_for_code(payload.via),
        )
        apply_application_prime_time(request.user, payload.description)
        if payload.dual_citizen:
            flag_pilot(request.user, DualCitizenFlag.Source.APPLICATION)

    logger.info(
        "Application to %s submitted by %s%s",
        corporation.name,
        request.user.username,
        (
            f" without meeting {len(blockers)} required rule(s)"
            if blockers
            else ""
        ),
    )

    return 200, {
        "status": application.status,
        "user_id": application.user.id,
        "corporation_id": application.corporation_id,
        "application_id": application.id,
    }


@router.get(
    "/corporations/{corporation_id}/applications/{application_id}",
    summary="Get a corporation application by ID",
    auth=AuthBearer(),
    response={
        200: CorporationApplicationDetailResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def get_corporation_application_by_id(
    request, corporation_id: int, application_id: int
):
    application = EveCorporationApplication.objects.filter(
        corporation_id=corporation_id, id=application_id
    ).first()
    if not application:
        return 404, ErrorResponse(detail="Application not found.")
    is_applicant = application.user_id == request.user.id
    if not is_applicant and not can_review_corporation_applications(
        request.user, corporation_id
    ):
        return 403, ErrorResponse(
            detail="You do not have permission to view this application."
        )
    characters = applicant_characters(application.user)
    character_list = [
        {
            "character_id": c.character_id,
            "character_name": c.character_name,
        }
        for c in characters
    ]
    # The applicant never sees why they were rejected, even when they also
    # review this corporation's applications.
    show_rejection = not is_applicant
    return {
        "status": application.status,
        "application_id": application.id,
        "user_id": application.user.id,
        "corporation_id": application.corporation_id,
        "description": application.description,
        "created_at": application.created_at,
        "updated_at": application.updated_at,
        "discord_thread": application.discord_thread_id,
        "characters": character_list,
        "rejection_reason": (
            application.rejection_reason or None if show_rejection else None
        ),
        "rejection_note": (
            application.rejection_note or None if show_rejection else None
        ),
    }


@router.post(
    "/corporations/{corporation_id}/applications/{application_id}/accept",
    summary="Accept a corporation application",
    auth=AuthBearer(),
    response={
        200: CorporationApplicationResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: FlaggedApplicantResponse,
    },
)
def accept_corporation_application(
    request,
    corporation_id: int,
    application_id: int,
    confirm_flags: bool = False,
):
    if not can_review_corporation_applications(request.user, corporation_id):
        return 403, {
            "detail": "You do not have permission to accept applications."
        }
    with transaction.atomic():
        application = _locked_application(corporation_id, application_id)
        if application is None:
            return 404, {"detail": "Application not found."}
        if (denied := _own_application(request.user, application)) is not None:
            return denied
        if application.status != "pending":
            return 400, {
                "detail": f"This application is already {application.status}."
            }
        # A pilot another alliance CEO marked can't rejoin needs a
        # confirmation, and the confirmation is recorded (#3198).
        flags = flags_blocking(application)
        if flags and not confirm_flags:
            return 409, flagged_response(application)
        application.status = "accepted"
        application.processed_by = request.user
        application.save()
        if flags:
            record_acceptance(application, flags, request.user)

    logger.info(
        "Application for %s accepted by %s",
        application.user.username,
        request.user.username,
    )

    return {
        "status": application.status,
        "user_id": application.user.id,
        "corporation_id": application.corporation_id,
        "application_id": application.id,
    }


@router.post(
    "/corporations/{corporation_id}/applications/{application_id}/reject",
    summary="Reject a corporation application",
    auth=AuthBearer(),
    response={
        200: CorporationApplicationResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def reject_corporation_application(
    request,
    corporation_id: int,
    application_id: int,
    payload: RejectCorporationApplicationRequest,
):
    if not can_review_corporation_applications(request.user, corporation_id):
        return 403, {
            "detail": "You do not have permission to accept applications."
        }
    with transaction.atomic():
        application = _locked_application(corporation_id, application_id)
        if application is None:
            return 404, {"detail": "Application not found."}
        if (denied := _own_application(request.user, application)) is not None:
            return denied
        if application.status != "pending":
            return 400, {
                "detail": f"This application is already {application.status}."
            }
        application.status = "rejected"
        application.processed_by = request.user
        application.rejection_reason = payload.reason
        application.rejection_note = payload.note.strip()
        application.save()

    logger.info(
        "Application for %s rejected by %s",
        application.user.username,
        request.user.username,
    )

    return {
        "status": application.status,
        "user_id": application.user.id,
        "corporation_id": application.corporation_id,
        "application_id": application.id,
    }


@router.post(
    "/corporations/{corporation_id}/applications/{application_id}/transfer",
    summary="Transfer a corporation application to another corporation",
    auth=AuthBearer(),
    response={
        200: CorporationApplicationResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def transfer_corporation_application(
    request,
    corporation_id: int,
    application_id: int,
    payload: TransferCorporationApplicationRequest,
):
    if not can_review_corporation_applications(request.user, corporation_id):
        return 403, {
            "detail": "You do not have permission to transfer applications."
        }

    target_corporation_id = payload.corporation_id
    with transaction.atomic():
        application = _locked_application(corporation_id, application_id)
        if application is None:
            return 404, {"detail": "Application not found."}
        if (denied := _own_application(request.user, application)) is not None:
            return denied
        if application.status != "pending":
            return 400, {
                "detail": "Only pending applications can be transferred."
            }
        if target_corporation_id == application.corporation_id:
            return 400, {
                "detail": "Application is already for this corporation."
            }

        target_corporation = EveCorporation.objects.filter(
            corporation_id=target_corporation_id
        ).first()
        if (
            not target_corporation
            or target_corporation.type not in RECRUITING_CORPORATION_TYPES
        ):
            return 404, {"detail": "Target corporation not found."}

        previous_corporation_id = application.corporation_id
        application.corporation_id = target_corporation_id
        # Restarts the recruiter clock for stall nudges (applications.nudges).
        application.transferred_at = timezone.now()
        application.save(
            update_fields=["corporation_id", "transferred_at", "updated_at"]
        )
    # A transfer is a new application for the receiving corporation's
    # recruiters: they get their own alliance history alert (#3198).
    transaction.on_commit(lambda: alert_application.delay(application.pk))

    transferred_by_username = request.user.username
    transaction.on_commit(
        lambda: notify_application_transferred_task.delay(
            application.id,
            previous_corporation_id,
            transferred_by_username,
        )
    )

    logger.info(
        "Application %s transferred from %s to %s by %s",
        application.id,
        previous_corporation_id,
        target_corporation_id,
        request.user.username,
    )

    return {
        "status": application.status,
        "user_id": application.user.id,
        "corporation_id": application.corporation_id,
        "application_id": application.id,
    }
