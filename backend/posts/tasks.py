import logging
from collections import Counter

from app.celery import app

from .covers import TryLater, picture_size
from .models import EvePost
from .router import extract_first_image_link

logger = logging.getLogger(__name__)

# Pictures read in one run. New posts come a few a day; this is for the first
# runs, which go through every post there is.
COVERS_PER_RUN = 60
# A host that fails this often in one run is left alone until the next. Not
# after the first: one picture that always fails would hide every older one.
FAILURES_PER_HOST = 3


@app.task(
    exclusive=15 * 60,
    expires=10 * 60,
    soft_time_limit=8 * 60,
    time_limit=9 * 60,
)
def measure_post_covers():
    """Read the size of each published post's first picture, once per picture.

    A picture that can't be read is remembered without a size. One whose host
    doesn't answer is tried again on the next run.
    """
    measured = 0
    failures: Counter[str] = Counter()
    posts = (
        EvePost.objects.filter(state="published")
        .order_by("-date_posted")
        .values_list("pk", "content", "cover_url")
    )
    for pk, content, cover_url in posts.iterator():
        url = extract_first_image_link(content)
        if not url or url == cover_url:
            continue
        host = url.split("/")[2]
        if failures[host] >= FAILURES_PER_HOST:
            continue
        if measured >= COVERS_PER_RUN:
            break
        try:
            size = picture_size(url)
        except TryLater as exc:
            logger.info("Post %s: %s", pk, exc)
            failures[host] += 1
            continue
        width, height = size or (None, None)
        EvePost.objects.filter(pk=pk).update(
            cover_url=url, cover_width=width, cover_height=height
        )
        measured += 1
    return measured
