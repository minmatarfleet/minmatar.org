"""Manage hub Celery tasks."""

from app.celery import app
from manage_hub.assistant_requests import expire_overdue


@app.task(expires=60 * 60, exclusive=10 * 60)
def expire_assistant_requests() -> int:
    """Close the assistant requests nobody answered in seven days, and tell
    the pilots who asked. Database only."""
    return expire_overdue()
