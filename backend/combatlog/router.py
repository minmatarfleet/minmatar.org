import gzip
import io
import logging
import zipfile
from typing import List

from ninja import Router
from pydantic import BaseModel

from django.contrib.auth.models import User
from django.db.models import Sum
from django.db.models.functions import Length
from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer, AuthOptional
from fleets.endpoints.helpers import _fleet_authorized
from fleets.models import EveFleet
from fleets.helpers.fc_rights import is_fleet_fc
from fleets.helpers.private_visibility import private_fleet_hidden_from
from fittings.models import EveFitting

from .combatlog import (
    LogAnalysis,
    LogTooLarge,
    analyze_parsed_log,
    check_log_size,
)

from .models import CombatLog
from groups.helpers.feature_access import can_use_feature

router = Router(tags=["Combat Logs"])

log = logging.getLogger(__name__)

# The most text a log may hold, however it is uploaded. A long session's log is
# a few MB; the request itself is capped at 10 MB by the proxy.
MAX_LOG_BYTES = 8 * 1024 * 1024

# What one pilot may keep stored: logs, and their text in all.
MAX_STORED_LOGS = 200
MAX_STORED_BYTES = 100 * 1024 * 1024


def _read_capped(stream) -> bytes:
    """Read at most MAX_LOG_BYTES from ``stream``, refusing anything more."""
    data = stream.read(MAX_LOG_BYTES + 1)
    if len(data) > MAX_LOG_BYTES:
        raise LogTooLarge()
    return data


def _unpack(content_type: str, body: bytes) -> bytes:
    """The log text inside a zip (its first file) or gzip upload."""
    if content_type == "application/zip":
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            with archive.open(archive.infolist()[0]) as first:
                return _read_capped(first)
    with gzip.GzipFile(fileobj=io.BytesIO(body)) as unpacked:
        return _read_capped(unpacked)


@router.post(
    "",
    description="Process an Eve combat log",
    response={
        200: LogAnalysis,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthOptional(),
    throttle=[CallerRateThrottle("20/m", scope="combatlog-analyse")],
    openapi_extra={
        "requestBody": {
            "content": {
                "text/plain": {"schema": {"type": "string"}},
                "application/zip": {
                    "schema": {"type": "string", "format": "binary"}
                },
                "application/gzip": {
                    "schema": {"type": "string", "format": "binary"}
                },
            },
        },
    },
)
def analyze_logs(
    request,
    store: bool = False,
    fleet_id: int = 0,
    fitting_id: int = 0,
    start_time: str = "",
    end_time: str = "",
):
    store = store or fleet_id > 0 or fitting_id > 0

    if store and not request.user.id:
        return 403, ErrorResponse(
            status=403,
            detail="Cannot store without user ID",
        )

    if store and (fleet_id > 0 or fitting_id > 0):
        denied = _check_links(request, fleet_id, fitting_id)
        if denied:
            return denied

    content, error = _read_log_text(request)
    if error:
        return error

    try:
        check_log_size(content)
    except LogTooLarge:
        return _too_large()

    if store and over_storage_quota(request.user.id, len(content)):
        return 400, ErrorResponse(
            status=400,
            detail="You have stored the most combat logs allowed; delete some first",
        )

    analysis = analyze_parsed_log(content)

    if store:
        combat_log = CombatLog(
            log_text=content,
            created_by_id=request.user.id,
            character_name=analysis.character_name,
            solar_system_name=analysis.final_system,
        )
        if fleet_id > 0:
            combat_log.fleet_id = fleet_id
        if fitting_id > 0:
            combat_log.fitting_id = fitting_id

        combat_log.save()

        set_ids(analysis, combat_log)

    return analysis


def _read_log_text(request):
    """``(text, None)`` for an upload, or ``(None, (status, error))``."""
    try:
        if request.content_type == "text/plain":
            if len(request.body) > MAX_LOG_BYTES:
                raise LogTooLarge()
            return request.body.decode("utf-8"), None
        if request.content_type in ("application/zip", "application/gzip"):
            return (
                _unpack(request.content_type, request.body).decode("utf-8"),
                None,
            )
    except LogTooLarge:
        return None, _too_large()
    except UnicodeDecodeError:
        return None, (
            400,
            ErrorResponse(status=400, detail="Combat log is not valid text"),
        )
    except (zipfile.BadZipFile, gzip.BadGzipFile, EOFError, IndexError):
        return None, (
            400,
            ErrorResponse(
                status=400, detail="Combat log archive could not be read"
            ),
        )
    return None, (
        400,
        ErrorResponse(
            status=400,
            detail="Content type not supported: " + request.content_type,
        ),
    )


def _too_large():
    return 400, ErrorResponse(
        status=400,
        detail="Combat log is too large",
    )


def _check_links(request, fleet_id: int, fitting_id: int):
    """A log may only be attached to a fleet the pilot can see and a fitting
    that exists. A fleet they cannot see answers as one that does not exist."""
    if fleet_id > 0 and _visible_fleet(request, fleet_id) is None:
        return 404, ErrorResponse(status=404, detail="Fleet not found")
    if (
        fitting_id > 0
        and not EveFitting.objects.filter(id=fitting_id).exists()
    ):
        return 404, ErrorResponse(status=404, detail="Fitting not found")
    return None


def _visible_fleet(request, fleet_id: int):
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if fleet is None:
        return None
    if is_srp_admin(request.user):
        return fleet
    if private_fleet_hidden_from(request.user, fleet.id):
        return None
    if not _fleet_authorized(request, fleet):
        return None
    return fleet


def over_storage_quota(user_id: int, new_bytes: int) -> bool:
    """True when storing ``new_bytes`` more would pass the pilot's quota."""
    stored = CombatLog.objects.filter(created_by_id=user_id).aggregate(
        total=Sum(Length("log_text"))
    )
    count = CombatLog.objects.filter(created_by_id=user_id).count()
    return (
        count >= MAX_STORED_LOGS
        or (stored["total"] or 0) + new_bytes > MAX_STORED_BYTES
    )


class LogSummary(BaseModel):
    id: int
    uploaded_at: str
    user_id: int = None
    fleet_id: int = None
    fitting_id: int = None
    character_name: str = None
    system_name: str = None
    fitting_name: str = None
    fitting_ship: int = None


@router.get(
    "",
    response={200: List[LogSummary], 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
)
def query_saved_logs(request, user_id: int = None, fleet_id: int = None):

    if request.user.id:
        user_id = request.user.id

    if fleet_id:
        fleet = _visible_fleet(request, fleet_id)
        if fleet is None:
            return 404, ErrorResponse(status=404, detail="Fleet not found")
        fc_id = fleet.created_by_id
        combat_logs = CombatLog.objects.filter(fleet_id=fleet_id)
    else:
        if request.user.id != user_id:
            return 403, ErrorResponse(
                detail="Not currently possible to see other's logs"
            )
        combat_logs = CombatLog.objects.filter(created_by_id=user_id)
        fc_id = None

    # The text is up to 8 MB a log, and a list shows none of it.
    combat_logs = (
        combat_logs.select_related("fitting").defer("log_text").order_by("pk")
    )

    results = []
    for record in combat_logs:
        if not can_view(record, user_id, fc_id, request.user):
            continue

        summary = LogSummary(
            id=record.id,
            uploaded_at=record.created_at.strftime("%m/%d/%Y, %H:%M:%S"),
        )
        if record.created_by:
            summary.user_id = record.created_by_id
        if record.fleet_id:
            summary.fleet_id = record.fleet_id
        if record.fitting_id:
            summary.fitting_id = record.fitting_id
            summary.fitting_name = record.fitting.name
            summary.fitting_ship = record.fitting.ship_id
        if record.character_name:
            summary.character_name = record.character_name
        if record.solar_system_name:
            summary.system_name = record.solar_system_name

        results.append(summary)

    return results


@router.get(
    "/{log_id}",
    response={
        200: LogAnalysis,
        400: ErrorResponse,
        404: ErrorResponse,
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_saved_log(request, log_id: int):
    try:
        db_log = CombatLog.objects.get(id=log_id)

        if db_log.fleet and is_fleet_fc(request.user, db_log.fleet):
            fc_id = request.user.id
        else:
            fc_id = None

        if not can_view(db_log, request.user.id, fc_id, request.user):
            return 403, ErrorResponse(
                detail="Not authorised to see this combat log"
            )

        try:
            check_log_size(db_log.log_text)
        except LogTooLarge:
            return _too_large()

        analysis = analyze_parsed_log(db_log.log_text)
        analysis.db_id = log_id
        set_ids(analysis, db_log)
        return analysis
    except CombatLog.DoesNotExist:
        return 404, ErrorResponse(
            status=404,
            detail="Combat log details not found",
        )


class DeleteStatus(BaseModel):
    deleted: bool
    message: str


@router.delete(
    "/{log_id}",
    description="Delete a stored combat log if you created it",
    response={200: DeleteStatus, 404: ErrorResponse, 403: ErrorResponse},
    auth=AuthBearer(),
)
def delete_saved_log(request, log_id: int):
    try:
        db_log = CombatLog.objects.get(id=log_id)
        if db_log.created_by_id != request.user.id:
            return 403, ErrorResponse(
                status=403,
                detail="You did not create this combat log",
            )
        db_log.delete()
        log.info(f"Combat log {log_id} deleted by creator ({request.user})")
        return 200, DeleteStatus(
            deleted=True, message=f"Combat log {log_id} deleted."
        )
    except CombatLog.DoesNotExist:
        return 404, ErrorResponse(
            status=404,
            detail=f"Combat log {log_id} not found",
        )


def set_ids(analysis, db_rec):
    if db_rec.id:
        analysis.db_id = db_rec.id
    if db_rec.created_by_id:
        analysis.user_id = db_rec.created_by_id
    if db_rec.fitting_id:
        analysis.fitting_id = db_rec.fitting_id
    if db_rec.fleet_id:
        analysis.fleet_id = db_rec.fleet_id


def can_view(
    combat_log: CombatLog, user_id: int, fc_id: int, current_user: User | None
) -> bool:
    if is_srp_admin(current_user):
        return True
    if combat_log.created_by is None:
        return False
    if user_id is None and fc_id is None:
        return False
    if combat_log.created_by_id == user_id:
        return True
    if user_id == fc_id:
        return True
    return False


def is_srp_admin(current_user):
    return current_user and can_use_feature(current_user, "srp.process")
