from datetime import datetime, timezone as dt_timezone

from django.test import Client
from django.contrib.auth.models import Permission
from django.db.models import signals
from django.utils import timezone

from app.test import TestCase
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from esi.models import Token
from posts.authors import MINMATAR_FLEET_AUTHOR_NAME
from posts.models import EvePost, EveTag
from posts.router import MAX_PAGE_SIZE, extract_first_image_link
from tribes.models import Tribe, TribeGroup

BASE_URL = "/api/blog"


class PostsRouterTestCase(TestCase):
    """Test cases for the blog posts router."""

    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_private_data",
        )

        # create test client
        self.client = Client()

        super().setUp()

    def test_page_size_is_kept_within_bounds(self):
        EvePost.objects.bulk_create(
            EvePost(
                title=f"Post {n}",
                slug=f"post-{n}",
                state="published",
                content="Text",
                user=self.user,
            )
            for n in range(MAX_PAGE_SIZE + 1)
        )
        for asked, served in (
            (-1, 1),
            (0, 1),
            (12, 12),
            (MAX_PAGE_SIZE, MAX_PAGE_SIZE),
            (2**70, MAX_PAGE_SIZE),
        ):
            with self.subTest(page_size=asked):
                response = self.client.get(
                    f"{BASE_URL}/posts?page_num=1&page_size={asked}"
                )
                self.assertEqual(200, response.status_code)
                self.assertEqual(served, len(response.json()))
                self.assertEqual(
                    str(MAX_PAGE_SIZE + 1), response["x-total-count"]
                )

    def test_basic_blog_post(self):
        response = self.client.get(
            f"{BASE_URL}/posts",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(0, len(response.json()))

        data = {
            "title": "Test post 1",
            "state": "draft",
            "seo_description": "Testing",
            "content": "This is a test",
            "tag_ids": [],
        }

        self.user.user_permissions.add(
            Permission.objects.get(codename="add_evepost")
        )
        response = self.client.post(
            f"{BASE_URL}/posts",
            data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)

        response = self.client.get(
            f"{BASE_URL}/posts",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        posts = response.json()
        self.assertEqual(1, len(posts))
        self.assertEqual("Test post 1", posts[0]["title"])

        post_id = posts[0]["post_id"]

        response = self.client.get(
            f"{BASE_URL}/posts/{post_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        post = response.json()
        self.assertEqual("This is a test", post["content"])

    def test_filter_posts_by_tag(self):
        propaganda = EveTag.objects.create(tag="Propaganda")
        frontlines = EveTag.objects.create(tag="Frontlines")

        propaganda_post = EvePost.objects.create(
            title="Propaganda post",
            state="published",
            seo_description="Propaganda",
            slug="propaganda-post",
            content="Propaganda body",
            user=self.user,
        )
        propaganda_post.tags.add(propaganda)

        other_post = EvePost.objects.create(
            title="Frontlines post",
            state="published",
            seo_description="Frontlines",
            slug="frontlines-post",
            content="Frontlines body",
            user=self.user,
        )
        other_post.tags.add(frontlines)

        response = self.client.get(
            f"{BASE_URL}/posts",
            {"tag_id": propaganda.id, "status": "published"},
        )
        self.assertEqual(200, response.status_code)
        posts = response.json()
        self.assertEqual(1, len(posts))
        self.assertEqual("Propaganda post", posts[0]["title"])

    def test_list_posts_includes_author_primary_character(self):
        token = Token.objects.create(character_id=634915984, user=self.user)
        character = EveCharacter.objects.create(
            character_id=634915984,
            character_name="BearThatCares",
            token=token,
            user=self.user,
        )
        set_primary_character(self.user, character)

        post = EvePost.objects.create(
            title="Authored post",
            state="published",
            seo_description="Testing author",
            slug="authored-post",
            content="Body",
            user=self.user,
        )

        response = self.client.get(
            f"{BASE_URL}/posts", {"status": "published"}
        )
        self.assertEqual(200, response.status_code)
        posts = response.json()
        self.assertEqual(1, len(posts))
        self.assertEqual(post.id, posts[0]["post_id"])
        self.assertEqual(634915984, posts[0]["author_character_id"])
        self.assertEqual("BearThatCares", posts[0]["author_character_name"])

    def test_list_posts_without_primary_character_uses_fleet_fallback(self):
        post = EvePost.objects.create(
            title="Fleet post",
            state="published",
            seo_description="Testing author fallback",
            slug="fleet-post",
            content="Body",
            user=self.user,
        )

        response = self.client.get(
            f"{BASE_URL}/posts", {"status": "published"}
        )
        self.assertEqual(200, response.status_code)
        posts = response.json()
        matching = [item for item in posts if item["post_id"] == post.id]
        self.assertEqual(1, len(matching))
        self.assertEqual(0, matching[0]["author_character_id"])
        self.assertEqual(
            MINMATAR_FLEET_AUTHOR_NAME, matching[0]["author_character_name"]
        )

    def test_filter_posts_by_tribe_group(self):
        tribe = Tribe.objects.create(name="Capitals", slug="capitals-posts")
        dreads = TribeGroup.objects.create(
            tribe=tribe, name="Dreads", code="dreads", is_active=True
        )
        mining = TribeGroup.objects.create(
            tribe=tribe, name="Mining", code="mining-posts", is_active=True
        )

        tagged = EvePost.objects.create(
            title="Dreads post",
            state="published",
            seo_description="Dreads",
            slug="dreads-post",
            content="Body",
            user=self.user,
        )
        tagged.tribe_groups.add(dreads)

        other = EvePost.objects.create(
            title="Mining post",
            state="published",
            seo_description="Mining",
            slug="mining-post-tagged",
            content="Body",
            user=self.user,
        )
        other.tribe_groups.add(mining)

        response = self.client.get(
            f"{BASE_URL}/posts",
            {"tribe_group_id": dreads.id, "status": "published"},
        )
        self.assertEqual(200, response.status_code)
        posts = response.json()
        self.assertEqual(1, len(posts))
        self.assertEqual("Dreads post", posts[0]["title"])
        self.assertEqual([dreads.id], posts[0]["tribe_group_ids"])

    def test_create_post_with_tribe_group_ids(self):
        tribe = Tribe.objects.create(name="Pulse", slug="pulse-posts")
        thinkspeak = TribeGroup.objects.create(
            tribe=tribe, name="Thinkspeak", code="thinkspeak", is_active=True
        )

        self.user.user_permissions.add(
            Permission.objects.get(codename="add_evepost")
        )
        # Pinning a post to a group's page needs the right to post as it.
        refused = self.client.post(
            f"{BASE_URL}/posts",
            {
                "title": "Thinkspeak post",
                "state": "draft",
                "seo_description": "Testing",
                "content": "Body",
                "tag_ids": [],
                "tribe_group_ids": [thinkspeak.id],
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(403, refused.status_code)
        self.assertFalse(
            EvePost.objects.filter(title="Thinkspeak post").exists()
        )
        self.make_superuser()
        response = self.client.post(
            f"{BASE_URL}/posts",
            {
                "title": "Thinkspeak post",
                "state": "draft",
                "seo_description": "Testing",
                "content": "Body",
                "tag_ids": [],
                "tribe_group_ids": [thinkspeak.id],
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        payload = response.json()
        self.assertEqual([thinkspeak.id], payload["tribe_group_ids"])
        post = EvePost.objects.get(id=payload["post_id"])
        self.assertEqual(
            [thinkspeak.id],
            list(post.tribe_groups.values_list("id", flat=True)),
        )

    def test_extract_first_image_from_bare_reddit_preview(self):
        url = extract_first_image_link(
            "Hello\nhttps://preview.redd.it/abc.png?width=10\nBye"
        )
        self.assertEqual(url, "https://preview.redd.it/abc.png?width=10")

    def test_extract_first_image_from_external_preview(self):
        url = extract_first_image_link(
            "https://external-preview.redd.it/abc.jpg?width=10&amp;s=1"
        )
        self.assertEqual(
            url, "https://external-preview.redd.it/abc.jpg?width=10&s=1"
        )


class PublicPostReadsTestCase(TestCase):
    """A stale browser session must not break the public post pages."""

    def test_expired_or_garbage_token_reads_as_anonymous(self):
        client = Client()
        for header in ("Bearer not-a-jwt", "Bearer ", "Basic abc"):
            response = client.get(
                f"{BASE_URL}/posts", HTTP_AUTHORIZATION=header
            )
            self.assertEqual(200, response.status_code, header)

    def test_no_token_still_works(self):
        response = Client().get(f"{BASE_URL}/posts")
        self.assertEqual(200, response.status_code)


class TagManagementTestCase(TestCase):
    """Create, rename and merge post tags (posts.tags.manage)."""

    def setUp(self):
        super().setUp()
        self.client = Client()
        self.headers = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def grant(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="change_evetag", content_type__app_label="posts"
            )
        )

    def _post(self, path, body):
        return self.client.post(
            f"{BASE_URL}{path}",
            body,
            content_type="application/json",
            **self.headers,
        )

    def test_forbidden_without_the_feature(self):
        self.assertEqual(403, self._post("/tags", {"tag": "Lore"}).status_code)
        self.assertFalse(EveTag.objects.exists())

    def test_create_and_rename(self):
        self.grant()
        response = self._post("/tags", {"tag": "  Lore  "})
        self.assertEqual(200, response.status_code)
        tag_id = response.json()["tag_id"]
        self.assertEqual("Lore", EveTag.objects.get(id=tag_id).tag)
        self.assertEqual(400, self._post("/tags", {"tag": "lore"}).status_code)
        renamed = self.client.patch(
            f"{BASE_URL}/tags/{tag_id}",
            {"tag": "Story"},
            content_type="application/json",
            **self.headers,
        )
        self.assertEqual(200, renamed.status_code)
        self.assertEqual("Story", EveTag.objects.get(id=tag_id).tag)

    def test_merge_moves_posts_and_deletes_source(self):
        self.grant()
        old = EveTag.objects.create(tag="Old")
        new = EveTag.objects.create(tag="New")
        post = EvePost.objects.create(
            title="Hello",
            seo_description="x",
            slug="hello",
            content="body",
            user=self.user,
        )
        post.tags.add(old)
        same = self._post(f"/tags/{old.id}/merge", {"into_tag_id": old.id})
        self.assertEqual(400, same.status_code)
        response = self._post(f"/tags/{old.id}/merge", {"into_tag_id": new.id})
        self.assertEqual(200, response.status_code)
        self.assertFalse(EveTag.objects.filter(id=old.id).exists())
        self.assertEqual([new], list(post.tags.all()))

    def _get(self, path):
        return self.client.get(f"{BASE_URL}{path}", **self.headers)

    def _tagged_post(self, slug, *tags):
        post = EvePost.objects.create(
            title=slug,
            seo_description="x",
            slug=slug,
            content="body",
            user=self.user,
        )
        post.tags.add(*tags)
        return post

    def test_counts_need_the_feature_and_sort_by_posts(self):
        lore = EveTag.objects.create(tag="Lore")
        guides = EveTag.objects.create(tag="Guides")
        EveTag.objects.create(tag="Empty")
        self._tagged_post("a", lore, guides)
        self._tagged_post("b", lore)
        self.assertEqual(403, self._get("/tags/counts").status_code)
        self.grant()
        response = self._get("/tags/counts")
        self.assertEqual(200, response.status_code)
        self.assertEqual(
            [("Lore", 2), ("Guides", 1), ("Empty", 0)],
            [(row["tag"], row["post_count"]) for row in response.json()],
        )

    def test_merge_preview_counts_shared_posts_once(self):
        old = EveTag.objects.create(tag="Propaganda")
        new = EveTag.objects.create(tag="Lore")
        self._tagged_post("a", old)
        self._tagged_post("b", old, new)
        self._tagged_post("c", new)
        path = f"/tags/{old.id}/merge-preview?into_tag_id={new.id}"
        self.assertEqual(403, self._get(path).status_code)
        self.grant()
        data = self._get(path).json()
        self.assertEqual(2, data["moving"])
        self.assertEqual(3, data["into_total"])
        self.assertEqual("Lore", data["into_tag"])
        same = self._get(f"/tags/{old.id}/merge-preview?into_tag_id={old.id}")
        self.assertEqual(400, same.status_code)
        missing = self._get(f"/tags/{old.id}/merge-preview?into_tag_id=999")
        self.assertEqual(404, missing.status_code)
        # A preview changes nothing.
        self.assertTrue(EveTag.objects.filter(id=old.id).exists())


class PostDateTestCase(TestCase):
    """A post's date can be corrected after it was imported (#3417)."""

    def test_new_post_is_dated_now(self):
        before = timezone.now()
        post = EvePost.objects.create(
            title="Fresh",
            seo_description="x",
            slug="fresh",
            content="x",
            user=self.user,
        )
        self.assertGreaterEqual(post.date_posted, before)

    def test_an_explicit_date_is_kept(self):
        first_ran = datetime(2024, 3, 1, 12, 0, tzinfo=dt_timezone.utc)
        post = EvePost.objects.create(
            title="Frontlines issue 1",
            seo_description="x",
            slug="frontlines-issue-1",
            content="x",
            user=self.user,
            date_posted=first_ran,
        )
        post.refresh_from_db()
        self.assertEqual(first_ran, post.date_posted)
