"""The python-jose exceptions django-esi catches."""


class JWTError(Exception):
    """The token is not valid."""


class ExpiredSignatureError(JWTError):
    """The token was valid once and has expired."""
