import logging

from app.celery import app
from battlereports.models import BattleReport
from battlereports.services import build

logger = logging.getLogger(__name__)


# Routed to the intel queue (app/queues.py) with the other long zKill walks.
@app.task(expires=6 * 60 * 60, exclusive=60 * 60)
def build_battle_report(report_id: int):
    report = BattleReport.objects.filter(id=report_id).first()
    if report is None:
        return None
    status = build.build(report)
    logger.info("Battle report %s built: %s", report.slug, status)
    return status
