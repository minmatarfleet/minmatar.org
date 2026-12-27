"""Published posts of every kind for Our content (#4019)."""

from datetime import datetime, timezone

from django.contrib.auth.models import User

from posts.models import EvePost, EveTag

VIDEO, TALL, PAPER = (1280, 720), (1000, 1400), (1080, 1797)

# title, tag, day, the picture's size (None: nobody has measured it)
POSTS = (
    ("EvE Online - The Cope - E2e retreats", "Videos", "2026-12-20", VIDEO),
    ("MDN E07 - E2e battlefield", "Metro Daily News", "2026-12-12", VIDEO),
    ("AAR: 200B DOWN IN DAL", "Dispatches", "2026-12-21", VIDEO),
    ("E2e newest poster", "Propaganda", "2026-12-22", TALL),
    ("E2e second poster", "Propaganda", "2026-12-18", VIDEO),
    ("E2e third poster", "Propaganda", "2026-12-17", None),
    ("E2e old poster", "Propaganda", "2025-03-02", TALL),
    ("EXTRA! EXTRA! E2e metropolis", "Metropolis", "2026-11-25", PAPER),
    ("EXTRA! EXTRA! E2e frontlines", "Frontlines", "2026-09-05", PAPER),
    ("WAIFU WARS - E02 E2e strikes back", "Waifu Wars", "2026-08-02", TALL),
    ("WAIFU WARS - E01 E2e invasion", "Waifu Wars", "2026-08-01", TALL),
)


def seed_site_posts(author: User) -> None:
    for number, (title, tag, day, size) in enumerate(POSTS):
        cover = f"https://i.ytimg.com/vi/Ac0J9tuAY-g/maxresdefault.jpg?post={number}"
        width, height = size or (None, None)
        post = EvePost.objects.create(
            state="published",
            title=title,
            slug=f"e2e-post-{number}",
            seo_description=title,
            content=f"![{title}]({cover})\n\nWords of {title}.",
            date_posted=datetime.fromisoformat(f"{day}T18:00:00").replace(
                tzinfo=timezone.utc
            ),
            user=author,
            cover_url=cover if size else None,
            cover_width=width,
            cover_height=height,
        )
        post.tags.add(EveTag.objects.get_or_create(tag=tag)[0])
