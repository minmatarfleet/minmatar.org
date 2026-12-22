"""ALLOWED_HOSTS from the environment.

Django builds absolute URLs and redirects from the Host header, so only the
names production is reached by are accepted. ``ALLOWED_HOSTS`` is a
comma-separated list (``api.minmatar.org,edge,localhost``). Unset, it is
``*`` with DEBUG on (local development) and loopback only with DEBUG off.
"""

LOOPBACK = ["localhost", "127.0.0.1"]


def parse_allowed_hosts(raw: str | None, debug: bool) -> list[str]:
    hosts = [host.strip() for host in (raw or "").split(",") if host.strip()]
    if hosts:
        return hosts
    return ["*"] if debug else list(LOOPBACK)
