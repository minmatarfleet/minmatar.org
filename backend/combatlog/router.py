import gzip
import io
import logging
import zipfile
from typing import List

from ninja import Router
from pydantic import BaseModel

from django.contrib.auth.models import User
from app.errors import ErrorResponse
from authentication import AuthBearer, AuthOptional
from fleets.models import EveFleet

from .combatlog import LogAnalysis, analyze_parsed_log

from .models import CombatLog
from groups.helpers.feature_access import can_use_feature

router = Router(tags=["Combat Logs"])

log = logging.getLogger(__name__)

# The most text a zip or gzip upload may unpack to. A long session's log is a
# few MB; the request itself is capped at 10 MB by the proxy.
MAX_LOG_BYTES = 32 * 1024 * 1024


class LogTooLarge(Exception):
    pass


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
    response={200: LogAnalysis, 400: ErrorResponse, 403: ErrorResponse},
    auth=AuthOptional(),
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

    if request.content_type == "text/plain":
        content = request.body.decode("utf-8")
    elif request.content_type in ("application/zip", "application/gzip"):
        try:
            content = _unpack(request.content_type, request.body).decode(
                "utf-8"
            )
        except LogTooLarge:
            return 400, ErrorResponse(
                status=400,
                detail="Combat log is too large once unpacked",
            )
        except (zipfile.BadZipFile, gzip.BadGzipFile, EOFError, IndexError):
            return 400, ErrorResponse(
                status=400,
                detail="Combat log archive could not be read",
            )
    else:
        return 400, ErrorResponse(
            status=400,
            detail="Content type not supported: " + request.content_type,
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
    response={200: List[LogSummary], 403: ErrorResponse},
    auth=AuthBearer(),
)
def query_saved_logs(request, user_id: int = None, fleet_id: int = None):

    if request.user.id:
        user_id = request.user.id

    if fleet_id:
        fc_id = EveFleet.objects.get(id=fleet_id).created_by_id
        combat_logs = CombatLog.objects.filter(fleet_id=fleet_id)
    else:
        if request.user.id != user_id:
            return 403, ErrorResponse(
                detail="Not currently possible to see other's logs"
            )
        combat_logs = CombatLog.objects.filter(created_by_id=user_id)
        fc_id = None

    combat_logs = combat_logs.select_related("fitting")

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
    response={200: LogAnalysis, 404: ErrorResponse, 403: ErrorResponse},
    auth=AuthBearer(),
)
def get_saved_log(request, log_id: int):
    try:
        db_log = CombatLog.objects.get(id=log_id)

        if db_log.fleet:
            fc_id = db_log.fleet.created_by_id
        else:
            fc_id = None

        if not can_view(db_log, request.user.id, fc_id, request.user):
            return 403, ErrorResponse(
                detail="Not authorised to see this combat log"
            )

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
