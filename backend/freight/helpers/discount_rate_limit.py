"""How often one visitor may use the public discount code endpoints.

Counted per client address, and per user too when signed in. See
``docs/freight/pricing.md``.
"""

from app.cache import cache_get, cache_set
from app.client_ip import client_ip
from freight.helpers.discounts import CODE_PATTERN, normalize
from notifications.rate_limit import acquire

# New codes tried on a quote: this many at once, then one a minute.
CODE_BURST = 10
CODE_PER_SECOND = 1 / 60
# A code already tried costs nothing again for this long, so recalculating a
# haul doesn't spend the allowance.
CODE_REMEMBERED_SECONDS = 60 * 60
# Quote log posts: this many at once, then one every ten seconds.
LOG_BURST = 10
LOG_PER_SECOND = 1 / 10


def _callers(request) -> list[str]:
    callers = [f"ip:{client_ip(request)}"]
    if request.auth.is_authenticated:
        callers.append(f"user:{request.auth.pk}")
    return callers


def _take(request, name: str, rate: float, burst: int) -> bool:
    # A list, not a generator: every bucket is charged.
    taken = [
        acquire(
            f"freight:{name}:{caller}",
            rate_per_second=rate,
            capacity=burst,
        )[0]
        for caller in _callers(request)
    ]
    return all(taken)


def may_try_code(request, text: str) -> bool:
    """Whether to look this code up for this caller."""
    code = normalize(text)
    if not CODE_PATTERN.fullmatch(code):
        # Never looked up, so there is nothing to limit.
        return True
    keys = [
        f"freight:code-tried:{caller}:{code}" for caller in _callers(request)
    ]
    if all(cache_get(key) for key in keys):
        return True
    if not _take(request, "code", CODE_PER_SECOND, CODE_BURST):
        return False
    for key in keys:
        cache_set(key, True, CODE_REMEMBERED_SECONDS)
    return True


def may_log_quote(request) -> bool:
    return _take(request, "quote-log", LOG_PER_SECOND, LOG_BURST)
