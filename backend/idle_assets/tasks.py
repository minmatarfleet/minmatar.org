from app.celery import app
from idle_assets.helpers.hull_use import refresh_hull_uses


@app.task(exclusive=30 * 60)
def refresh_hull_uses_task() -> int:
    """When every pilot last used the hulls they own (docs/idle-assets.md)."""
    return refresh_hull_uses()
