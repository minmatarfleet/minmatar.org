"""The words on the corporation page that the CEO and directors edit:
tagline, line for new pilots, headline, About us, Notable participation and How we fly.
"""

from __future__ import annotations

import re

from app.profanity import find_profanity
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.models import EveCorporation

FIELDS = (
    "tagline",
    "new_pilots_line",
    "introduction",
    "biography",
    "highlights",
    "activity_summary",
)
ONE_LINE_FIELDS = ("tagline", "new_pilots_line", "introduction")

# The tagline is a few words, and the headline what fits on the corporation's
# slide (SLIDE_TEXT_MAX in the site's showcase.ts); the rest are Markdown
# sections.
TAGLINE_MAX = EveCorporation._meta.get_field("tagline").max_length
NEW_PILOTS_LINE_MAX = EveCorporation._meta.get_field(
    "new_pilots_line"
).max_length
INTRODUCTION_MAX = 160
TEXT_MAX = 10000


class PageTextError(ValueError):
    def __init__(self, code: str, field: str, words=None):
        super().__init__(code)
        self.code = code
        self.field = field
        self.words = list(words or [])


def editable_corporation(user, corporation_id: int):
    """(corporation, None), or (None, an error response) when it doesn't
    exist or the user isn't its CEO or a director."""
    corporation = EveCorporation.objects.filter(
        corporation_id=corporation_id
    ).first()
    if corporation is None:
        return None, (404, {"detail": "not_found"})
    if not can_edit_corporation_settings(user, corporation):
        return None, (403, {"detail": "not_allowed"})
    return corporation, None


def page_text(corporation: EveCorporation) -> dict:
    return {
        "corporation_id": corporation.corporation_id,
        **{field: getattr(corporation, field) or "" for field in FIELDS},
        "tagline_max": TAGLINE_MAX,
        "new_pilots_line_max": NEW_PILOTS_LINE_MAX,
        "introduction_max": INTRODUCTION_MAX,
        "text_max": TEXT_MAX,
    }


def _limit(field: str) -> int:
    return {
        "tagline": TAGLINE_MAX,
        "new_pilots_line": NEW_PILOTS_LINE_MAX,
        "introduction": INTRODUCTION_MAX,
    }.get(field, TEXT_MAX)


def _same_line(value: str, saved: str) -> bool:
    """Whether a one-line field came back as it was saved. The form's input
    drops the line breaks that older text has."""
    return value in (
        " ".join(saved.split()),
        " ".join(re.sub(r"[\r\n]", "", saved).split()),
    )


def save_page_text(corporation: EveCorporation, changes: dict) -> list[str]:
    """Save the given fields (None leaves one alone) and return the names
    of those that changed. Nothing saves if any field is refused: too long
    when it changed, or containing profanity."""
    cleaned = {}
    for field in FIELDS:
        value = changes.get(field)
        if value is None:
            continue
        value = value.strip()
        saved = getattr(corporation, field) or ""
        changed = value != saved
        if field in ONE_LINE_FIELDS:
            value = " ".join(value.split())
            changed = not _same_line(value, saved)
        # Text saved before the limit existed can stay as long as it is.
        if changed and len(value) > _limit(field):
            raise PageTextError("too_long", field)
        words = find_profanity(value)
        if words:
            raise PageTextError("profanity", field, words)
        if changed:
            cleaned[field] = value
    for field, value in cleaned.items():
        setattr(corporation, field, value)
    if cleaned:
        corporation.save(update_fields=[*cleaned, "updated_at"])
    return list(cleaned)
