import logging

from app.celery import app
from help_tickets.build_applications import open_build_tickets, process_ticket
from help_tickets.models import HelpTicket

logger = logging.getLogger(__name__)

# Hourly; each ticket costs a few Discord calls and two ESI reads.
BUILD_RUN_SECONDS = 30 * 60
# A ticket's own run: right after it opens or the applicant confirms.
BUILD_TICKET_SECONDS = 5 * 60


@app.task(expires=BUILD_RUN_SECONDS, exclusive=BUILD_RUN_SECONDS)
def process_build_applications_task():
    """Queue a check of every open BUILD application ticket
    (help_tickets.build_applications)."""
    queued = 0
    for ticket_id in open_build_tickets().values_list("id", flat=True):
        process_build_ticket_task.delay(ticket_id)
        queued += 1
    return queued


@app.task(expires=BUILD_TICKET_SECONDS, exclusive=BUILD_TICKET_SECONDS)
def process_build_ticket_task(ticket_id: int):
    """Update one BUILD ticket's checklist, remind, ping or close it."""
    ticket = (
        HelpTicket.objects.select_related("category", "opener")
        .filter(pk=ticket_id)
        .first()
    )
    if ticket is None:
        return "missing"
    outcome = process_ticket(ticket)
    logger.info("BUILD ticket %s: %s", ticket_id, outcome)
    return outcome
