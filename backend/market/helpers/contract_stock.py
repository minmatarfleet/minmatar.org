"""Helpers for whether market contracts count toward stock / expectations."""

from django.db.models import Q
from django.utils import timezone

# Shared with content matching (kept here to avoid model <-> match circular imports).
# Below it, contents don't say which fit an unnamed contract is, and a contract
# named after a fit gets a warning.
MATCH_THRESHOLD = 0.80


def outstanding_stock_q() -> Q:
    """
    Outstanding contracts that count toward stock.

    A contract named after a fit counts whatever is in it. One without a name
    we know has a fit only when its contents match one at MATCH_THRESHOLD.
    """
    return Q(status="outstanding", fitting_id__isnull=False)


def still_up_q() -> Q:
    """ESI still says "outstanding" for a while after a contract runs out."""
    return Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
