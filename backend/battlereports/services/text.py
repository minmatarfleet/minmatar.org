"""Titles, descriptions and side names go out under the alliance's name
(link previews included), so they pass the profanity check."""

from app.profanity import find_profanity


class TextError(ValueError):
    pass


def check(*values: str) -> None:
    for value in values:
        if value and find_profanity(value):
            raise TextError("Keep titles and side names clean.")
