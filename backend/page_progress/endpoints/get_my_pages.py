"""GET /mine — the caller's reading progress on every page they have opened."""

from collections import defaultdict
from datetime import datetime

from ninja import Schema

from authentication import AuthBearer
from page_progress.models import UserPageProgress, UserPageSectionProgress

MAX_PAGES = 200


class MyPageProgressResponse(Schema):
    page_key: str
    version: str
    read_sections: list[str]
    is_acknowledged: bool
    last_seen_at: datetime


PATH = "mine"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Reading progress on the caller's pages, newest first.",
    "auth": AuthBearer(),
    "response": {200: list[MyPageProgressResponse]},
}


def get_my_pages(request, prefix: str = ""):
    """
    One row per page and version, newest first. ``prefix`` keeps the pages
    whose key starts with it, such as ``guides/``.
    """
    pages = list(
        UserPageProgress.objects.filter(
            user=request.user, page_key__startswith=prefix
        ).order_by("-last_seen_at", "-pk")[:MAX_PAGES]
    )
    sections = defaultdict(list)
    for page_key, version, section_id in (
        UserPageSectionProgress.objects.filter(
            user=request.user,
            page_key__in={page.page_key for page in pages},
        )
        .order_by("pk")
        .values_list("page_key", "version", "section_id")
    ):
        sections[(page_key, version)].append(section_id)

    return [
        MyPageProgressResponse(
            page_key=page.page_key,
            version=page.version,
            read_sections=sections[(page.page_key, page.version)],
            is_acknowledged=page.is_acknowledged,
            last_seen_at=page.last_seen_at,
        )
        for page in pages
    ]
