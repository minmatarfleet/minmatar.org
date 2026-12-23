"""Fetch a URL on the address that was checked, with a cap on the body.

Checking a host name and then letting the HTTP library resolve it again lets
the name answer differently the second time. `pinned_to` makes the connection
to the checked address while the URL, the Host header and the TLS name stay
those of the host. Inside it only the pinned host can be connected to: a
connection to any other name is refused rather than looked up again.
"""

from __future__ import annotations

import contextlib
import contextvars
import ipaddress
import socket

import idna
import urllib3.util.connection as _connection

_pins: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "safe_fetch_pins", default=None
)
_real_create_connection = _connection.create_connection


class UnsafeAddress(ValueError):
    """The host is not on a public address."""


class UnresolvedHost(UnsafeAddress):
    """The host name doesn't resolve."""


class UnpinnedHost(OSError):
    """A connection inside `pinned_to` went to a host that wasn't checked."""


def connect_name(host: str) -> str:
    """The host as the HTTP library connects to it: lower case, without
    brackets or a trailing dot, an international name in its ASCII form."""
    name = (host or "").strip("[]").rstrip(".").lower()
    if name.isascii():
        return name
    try:
        return idna.encode(name, uts46=True).decode("ascii").lower()
    except idna.IDNAError as exc:
        raise UnsafeAddress(f"{host} is not a host name") from exc


def public_address(host: str) -> str:
    """A public address for the host.

    Raises UnresolvedHost when the name doesn't resolve, and UnsafeAddress
    when any address it resolves to is not public.
    """
    name = connect_name(host)
    try:
        literal = ipaddress.ip_address(name)
    except ValueError:
        literal = None
    if literal is not None:
        if not literal.is_global:
            raise UnsafeAddress(f"{host} is not public")
        return str(literal)
    try:
        infos = socket.getaddrinfo(name, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnresolvedHost(f"{host} doesn't resolve") from exc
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
    """urllib3's connect. Inside `pinned_to` it goes to the pinned address,
    and refuses a host that has none."""
    host, port = address
    if _pins.get() is None:
        return _real_create_connection(address, *args, **kwargs)
    pinned = pinned_address(host)
    if pinned is None:
        raise UnpinnedHost(f"{host} was not checked before connecting")
    return _real_create_connection((pinned, port), *args, **kwargs)


_connection.create_connection = create_connection


def pinned_address(host: str) -> str | None:
    """The address connections to this host are pinned to right now."""
    return (_pins.get() or {}).get(connect_name(host))


@contextlib.contextmanager
def pinned_to(host: str, address: str):
    """Connections made inside go to `address`, and only for `host`.

    Keep other requests (a bucket upload, another API) outside the block.
    """
    if not address:
        raise UnresolvedHost(f"{host} has no checked address")
    token = _pins.set({**(_pins.get() or {}), connect_name(host): address})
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
