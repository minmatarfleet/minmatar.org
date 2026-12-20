"""Fetch a URL on the address that was checked, with a cap on the body.

Checking a host name and then letting the HTTP library resolve it again lets
the name answer differently the second time. `pinned_to` makes the connection
to the checked address while the URL, the Host header and the TLS name stay
those of the host.
"""

from __future__ import annotations

import contextlib
import contextvars
import ipaddress
import socket

import urllib3.util.connection as _connection

_pins: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "safe_fetch_pins", default=None
)
_real_create_connection = _connection.create_connection


class UnsafeAddress(ValueError):
    """The host is not on a public address."""


def public_address(host: str) -> str | None:
    """A public address for the host; None when the name doesn't resolve.

    Raises UnsafeAddress when any address it resolves to is not public.
    """
    host = (host or "").strip("[]").rstrip(".")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if not literal.is_global:
            raise UnsafeAddress(f"{host} is not public")
        return str(literal)
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return None
    addresses = []
    for info in infos:
        try:
            addresses.append(ipaddress.ip_address(info[4][0]))
        except ValueError as exc:
            raise UnsafeAddress(f"{host} resolves oddly") from exc
    if not addresses or not all(a.is_global for a in addresses):
        raise UnsafeAddress(f"{host} is not public")
    return str(addresses[0])


def create_connection(address, *args, **kwargs):
    """urllib3's connect, going to the pinned address for a pinned host."""
    host, port = address
    pinned = (_pins.get() or {}).get(str(host).lower())
    return _real_create_connection((pinned or host, port), *args, **kwargs)


_connection.create_connection = create_connection


def pinned_address(host: str) -> str | None:
    """The address connections to this host are pinned to right now."""
    return (_pins.get() or {}).get((host or "").lower())


@contextlib.contextmanager
def pinned_to(host: str, address: str | None):
    """Connections to `host` made inside go to `address` (None: unchanged)."""
    pins = dict(_pins.get() or {})
    if address:
        pins[(host or "").lower()] = address
    token = _pins.set(pins)
    try:
        yield
    finally:
        _pins.reset(token)


def read_capped(response, limit: int) -> bytes:
    """The body of a streamed response; ValueError when it is over `limit`.

    The body is also kept on the response, so `.json()` and `.text` work.
    """
    body = bytearray()
    for chunk in response.iter_content(chunk_size=64 * 1024):
        body.extend(chunk)
        if len(body) > limit:
            response.close()
            raise ValueError(f"The reply is larger than {limit} bytes.")
    response._content = bytes(body)  # pylint: disable=protected-access
    response._content_consumed = True  # pylint: disable=protected-access
    return response._content  # pylint: disable=protected-access
