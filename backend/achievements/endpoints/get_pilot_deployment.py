from ninja import Router

from achievements.constants import TOP_PILOTS
from achievements.endpoints.schemas import PilotDeploymentDetail
from achievements.helpers.access import can_see_pilots, pilot_by_main
from achievements.helpers.deployments import all_deployments
from achievements.models import DeploymentTotals, PilotDeployment
from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters.identity import primary_refs_for_users

router = Router(tags=["Achievements"])


@router.get(
    "/pilots/{int:character_id}/deployments/{code}",
    response={
        200: PilotDeploymentDetail,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="A pilot's part in one deployment, and who fought the most days",
)
def get_pilot_deployment(request, character_id: int, code: str):
    player, refused = pilot_by_main(request.user, character_id)
    if refused:
        return refused
    deployment = next(
        (row for row in all_deployments() if row.code == code), None
    )
    mine = PilotDeployment.objects.filter(
        user=player.user, deployment=code
    ).first()
    if deployment is None or mine is None:
        return 404, {"detail": "This pilot has no stamp for that deployment."}
    totals = DeploymentTotals.objects.filter(deployment=code).first()
    leaders = (
        list(
            PilotDeployment.objects.filter(
                deployment=code, rank__lte=TOP_PILOTS
            ).order_by("rank")
        )
        if can_see_pilots(request.user)
        else []
    )
    mains = primary_refs_for_users([row.user_id for row in leaders])
    return {
        "code": deployment.code,
        "name": deployment.name,
        "start": deployment.start,
        "end": deployment.end,
        "path": deployment.path,
        "days": mine.days,
        "total_days": deployment.days,
        "fleets": mine.fleets,
        "total_fleets": totals.fleets if totals else mine.fleets,
        "kills": mine.kills,
        "rank": mine.rank,
        "top": [
            {
                "character_id": mains[row.user_id][0],
                "character_name": mains[row.user_id][1],
                "rank": row.rank,
                "days": row.days,
            }
            for row in leaders
            if row.user_id in mains
        ],
    }
