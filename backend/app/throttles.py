"""Per-caller rate limits for the anonymous endpoints that cost the most.

``ninja.throttling`` keeps the request times in the Django cache. A signed-in
caller is counted by account, anyone else by the client address
``app.client_ip`` trusts, so a forged X-Forwarded-For entry buys nothing.
"""

from django.conf import settings
from ninja.errors import Throttled
from ninja.throttling import SimpleRateThrottle

from app.client_ip import client_ip


class CallerRateThrottle(SimpleRateThrottle):
    """``CallerRateThrottle("30/m", scope="appraise")``: 30 requests a minute
    for each caller, counted separately for each ``scope``."""

    def __init__(self, rate: str, scope: str):
        self.scope = scope
        super().__init__(rate=rate)

    def allow_request(self, request) -> bool:
        if getattr(settings, "API_THROTTLE_DISABLED", False):
            return True
        return super().allow_request(request)

    def spend(self, request, units: int) -> None:
        """Count ``units`` of work, for an endpoint whose requests differ in
        cost. Raises Throttled (429) at the first unit over the rate."""
        for _ in range(units):
            if not self.allow_request(request):
                wait = self.wait()
                raise Throttled(wait=int(wait) if wait else None)

    def get_cache_key(self, request):
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            ident = f"user-{user.pk}"
        else:
            ident = client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
