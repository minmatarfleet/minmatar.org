"""jose.jwt.decode, done by PyJWT."""

import jwt as pyjwt

from jose.exceptions import ExpiredSignatureError, JWTError

# The algorithm EVE SSO signs with. Fixed here, so a token or a key set can
# never choose a weaker one.
ALGORITHM = "RS256"


def decode(token, key, algorithms=None, audience=None, issuer=None):
    """The claims of a token signed by `key` (a JWK, as a dict).

    Raises ExpiredSignatureError for an expired token and JWTError for
    any other token that doesn't pass.
    """
    allowed = [algorithms] if isinstance(algorithms, str) else algorithms
    if ALGORITHM not in (allowed or ()):
        raise JWTError(f"Only {ALGORITHM} tokens can be checked")
    try:
        return pyjwt.decode(
            token,
            pyjwt.PyJWK.from_dict(key, algorithm=ALGORITHM),
            algorithms=[ALGORITHM],
            audience=audience,
            issuer=issuer,
            # As python-jose does: a token issued a second "in the future"
            # is a clock difference with EVE's servers, not a bad token.
            options={"verify_iat": False},
        )
    except pyjwt.ExpiredSignatureError as error:
        raise ExpiredSignatureError(str(error)) from error
    except pyjwt.PyJWTError as error:
        raise JWTError(str(error)) from error
