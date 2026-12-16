import logging

from app.celery import app
from battlereports.models import BattleReport
from battlereports.services import build

logger = logging.getLogger(__name__)


# Routed to the intel queue (app/queues.py) with the other long zKill walks.
# The build's caps (services/build.py) keep the worst case near 10 minutes;
# ``expires`` matches BattleReport.BUILD_EXPIRES.
@app.task(expires=6 * 60 * 60, exclusive=30 * 60)
def build_battle_report(report_id: int):
    report = BattleReport.objects.filter(id=report_id).first()
    if report is None:
        return None
    try:
        status = build.build(report)
    except Exception:
        # Sentry gets the error; the pilot sees a failed report they can
        # rebuild instead of one stuck in Building.
        build.fail(report)
        raise
    logger.info("Battle report %s built: %s", report.slug, status)
    return status
