"""Named quiz links: made on the site for one place or one pilot, with what
came of each. The scout's replies (links with a thread) are left out."""

from __future__ import annotations

from django.db import IntegrityError, transaction

from eveonline.helpers.characters.identity import primary_refs_for_users
from recruitment.link_results import QUIZ_TARGET, link_results
from recruitment.models import ScoutOutreach
from recruitment.scout_links import new_code, tracked_base_url

# Far more than we make in a year; keeps one page from reading them all.
MOST_LINKS = 500

NAME_LENGTH = ScoutOutreach._meta.get_field("name").max_length


class LinkNameError(ValueError):
    """The name is empty or too long."""


def _clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise LinkNameError("Give the link a name")
    if len(name) > NAME_LENGTH:
        raise LinkNameError(f"Use {NAME_LENGTH} characters or fewer")
    return name


def _named():
    return ScoutOutreach.objects.filter(thread_url__isnull=True)


def _with_results(links: list[ScoutOutreach]) -> list[dict]:
    results = link_results(link.pk for link in links)
    makers = primary_refs_for_users(
        link.created_by_id for link in links if link.created_by_id
    )
    return [
        {
            "code": link.code,
            "name": link.name or link.code,
            "place": link.surface,
            "url": f"{tracked_base_url(link.code)}{QUIZ_TARGET}",
            "made_by": makers.get(link.created_by_id, (0, None))[1],
            "created_at": link.created_at,
            "opened": results[link.pk]["quiz_opened"],
            "finished": results[link.pk]["quiz_finished"],
            "applied": results[link.pk]["applied"],
            "accepted": results[link.pk]["accepted"],
            "matched": results[link.pk]["matched"],
        }
        for link in links
    ]


def named_links() -> list[dict]:
    """The newest named links, the ones that brought in the most pilots
    first."""
    return sorted(
        _with_results(list(_named().order_by("-created_at")[:MOST_LINKS])),
        key=lambda row: (row["accepted"], row["applied"], row["opened"]),
        reverse=True,
    )


def make_named_link(*, place: str, name: str, user) -> dict:
    name = _clean_name(name)
    for _ in range(5):
        try:
            with transaction.atomic():
                link = ScoutOutreach.objects.create(
                    code=new_code(), surface=place, name=name, created_by=user
                )
            return _with_results([link])[0]
        except IntegrityError:
            # The code is taken: try another.
            continue
    raise RuntimeError("Could not allocate a link code")


def rename_link(*, code: str, name: str) -> dict | None:
    name = _clean_name(name)
    link = _named().filter(code=code).first()
    if link is None:
        return None
    link.name = name
    link.save(update_fields=["name"])
    return _with_results([link])[0]
