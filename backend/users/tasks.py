from app.celery import app
from users.deletion import delete_due


@app.task(exclusive=3600)
def delete_scheduled_accounts():
    """Delete the accounts whose recovery window has passed (#3225)."""
    return delete_due()
