# python-jose, replaced

django-esi checks the access tokens EVE SSO returns with `python-jose`. That library and the `ecdsa` library it
installs have open security advisories and no fixed release, so the backend installs this package under the same name
instead (`backend/Pipfile`). It has the one function and two exceptions django-esi imports, and does the check with
PyJWT, which the backend already uses for its own tokens.

It accepts and rejects the same EVE tokens as the original (`backend/users/test_esi_token_check.py`), except that it
only allows RS256, the algorithm EVE signs with, a token must name its audience, and headers are read more strictly (an
unknown `crit`, a `kid` that isn't text). It doesn't look at `iat`, the time of issue, at all.

Remove this folder and its Pipfile line when django-esi stops requiring `python-jose`, or when `python-jose` publishes a
fixed release that no longer needs `ecdsa`.

CI and `scripts/ci_local.py` reuse an environment while `Pipfile.lock` stays the same, so after changing the code here,
relock (`pipenv lock`) or rebuild the environment before trusting a test run.
