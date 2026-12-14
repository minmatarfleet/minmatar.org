"""Shared helpers for backend tests.

Import these instead of re-implementing them per test module, so a change
to how the site signs its tokens is made once.
"""

import signal
from contextlib import contextmanager

from users.jwt_auth import encode_jwt


def make_token(user) -> str:
    """A bearer JWT for user, signed the way the site signs its own."""
    return encode_jwt({"user_id": user.pk})


def auth_headers(user) -> dict:
    """Django test client kwargs that authenticate as user."""
    return {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}


@contextmanager
def time_limit(seconds):
    """Fail the test, instead of hanging the run, when the block never ends.

    For code that takes hostile text (a pasted log, an uploaded file): a
    parser stuck in a loop fails here after `seconds`. The alarm repeats every
    second after that, because code that catches every exception would
    swallow the first one and go on looping.

    Uses SIGALRM, so it works on the main thread of a POSIX process (how the
    test runner runs each test) and one limit can't sit inside another.
    """
    expired = False
    armed = True

    def on_alarm(signum, frame):
        nonlocal expired
        expired = True
        if armed:
            raise AssertionError(f"still running after {seconds} seconds")

    previous = signal.signal(signal.SIGALRM, on_alarm)
    signal.setitimer(signal.ITIMER_REAL, seconds, 1)
    try:
        try:
            yield
        finally:
            # From here an alarm only sets the flag, so the lines that switch
            # it off always run.
            armed = False
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    if expired:
        raise AssertionError(f"took longer than {seconds} seconds")
