"""Tribe group posts: visibility, publishing rights, announcement."""

from unittest.mock import patch

from django.test import Client

from app.test import TestCase
from app.testing import make_token
from posts.models import EvePost
from tribes.models import TribeGroup
from tribes.models import TribeGroupChief
from tribes.tests.publishing_fixtures import (
    GROUP_CHANNEL_ID,
    ROLE_ID,
    add_member,
    make_tribe_group,
    make_user,
)

BASE_URL = "/api/blog"


class GroupPostTests(TestCase):
    def setUp(self):
        super().setUp()
        self.group = make_tribe_group()
        self.other_group = make_tribe_group(
            "Carriers", "capitals.carriers", role_id=None
        )
        self.author = make_user("author")
        add_member(self.group, self.author)
        self.member = make_user("member")
        add_member(self.group, self.member)
        self.chief = make_user("chief")
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.chief
        )
        self.outsider = make_user("outsider", perms=("add_evepost",))

    def call(self, method, path, user=None, data=None):
        kwargs = {}
        if user is not None:
            kwargs["HTTP_AUTHORIZATION"] = f"Bearer {make_token(user)}"
        if data is not None:
            kwargs["data"] = data
            kwargs["content_type"] = "application/json"
        return getattr(Client(), method)(f"{BASE_URL}{path}", **kwargs)

    def post(self, title, **fields):
        values = {
            "title": title,
            "state": "published",
            "seo_description": "",
            "slug": EvePost.generate_slug(title),
            "content": "Body",
            "user": self.author,
        }
        values.update(fields)
        return EvePost.objects.create(**values)

    def listed(self, user=None, query=""):
        response = self.call("get", f"/posts{query}", user)
        self.assertEqual(response.status_code, 200, response.content)
        return {row["post_id"] for row in response.json()}

    def payload(self, **fields):
        data = {
            "title": "Dread doctrine update",
            "state": "published",
            "seo_description": "New fits",
            "content": "Fits",
            "tag_ids": [],
            "host_group_id": self.group.id,
        }
        data.update(fields)
        return data

    def test_members_only_post_hidden_in_list_and_detail(self):
        public = self.post("Public")
        group_public = self.post("Group public", host_group=self.group)
        hidden = self.post("Hidden", host_group=self.group, members_only=True)

        self.assertEqual(self.listed(), {public.id, group_public.id})
        self.assertEqual(
            self.listed(self.outsider), {public.id, group_public.id}
        )
        for user in (self.member, self.chief, self.author):
            self.assertIn(hidden.id, self.listed(user))

        response = self.call("get", f"/posts/{hidden.id}")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "members_only")
        self.assertEqual(response.json()["host_group"]["name"], "Dreads")
        self.assertNotIn("Body", response.content.decode())
        self.assertEqual(
            self.call("get", f"/posts/{hidden.id}", self.outsider).status_code,
            403,
        )
        response = self.call("get", f"/posts/{hidden.id}", self.member)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["members_only"])
        self.assertEqual(response.json()["host_group"]["id"], self.group.id)

        response = self.call("get", f"/posts/{public.id}")
        self.assertIsNone(response.json()["host_group"])
        self.assertFalse(response.json()["members_only"])

    def test_tribe_group_filter_includes_hosted_and_tagged(self):
        hosted = self.post("Hosted", host_group=self.group)
        tagged = self.post("Tagged")
        tagged.tribe_groups.add(self.group)
        self.post("Elsewhere", host_group=self.other_group)
        self.assertEqual(
            self.listed(query=f"?tribe_group_id={self.group.id}"),
            {hosted.id, tagged.id},
        )

    @patch("posts.announce.queue_channel_message")
    def test_create_needs_post_right(self, queue):
        response = self.call("post", "/posts", self.member, self.payload())
        self.assertEqual(response.status_code, 403)
        # posts.create alone doesn't let you post as a group.
        response = self.call("post", "/posts", self.outsider, self.payload())
        self.assertEqual(response.status_code, 403)

        self.group.post_policy = TribeGroup.POLICY_MEMBERS
        self.group.save()
        response = self.call(
            "post", "/posts", self.member, self.payload(members_only=True)
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["members_only"])
        queue.assert_not_called()

    @patch("posts.announce.queue_channel_message")
    def test_group_without_alliance_posts_stores_members_only(self, queue):
        self.group.allow_alliance_posts = False
        self.group.save()
        response = self.call("post", "/posts", self.chief, self.payload())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(EvePost.objects.get().members_only)

    @patch("posts.announce.queue_channel_message")
    def test_announce_once_on_first_publish(self, queue):
        response = self.call(
            "post",
            "/posts",
            self.chief,
            self.payload(state="draft", announce=True),
        )
        self.assertEqual(response.status_code, 200, response.content)
        post_id = response.json()["post_id"]
        queue.assert_not_called()

        self.call(
            "patch",
            f"/posts/{post_id}",
            self.chief,
            {"state": "published", "announce": True},
        )
        queue.assert_called_once()
        channel_id = queue.call_args[0][0]
        payload = queue.call_args[1]["payload"]
        message = payload["content"]
        # The group's role pings; the title (author text) never does.
        self.assertEqual(
            {"parse": ["users"], "roles": [str(ROLE_ID)]},
            payload["allowed_mentions"],
        )
        self.assertEqual(channel_id, GROUP_CHANNEL_ID)
        self.assertTrue(message.startswith(f"<@&{ROLE_ID}> "))
        self.assertIn("**Dread doctrine update**", message)
        self.assertIn(
            f"/alliance/propaganda/dread-doctrine-update-{post_id}", message
        )
        self.assertIsNotNone(EvePost.objects.get(id=post_id).announced_at)

        self.call(
            "patch",
            f"/posts/{post_id}",
            self.chief,
            {"content": "Edited", "announce": True},
        )
        queue.assert_called_once()

    def test_edit_rights(self):
        post = self.post("Group post", host_group=self.group)
        # The author without posts.edit, and the group's chief, may edit.
        response = self.call(
            "patch", f"/posts/{post.id}", self.author, {"content": "A"}
        )
        self.assertEqual(response.status_code, 200, response.content)
        response = self.call(
            "patch", f"/posts/{post.id}", self.chief, {"content": "B"}
        )
        self.assertEqual(response.status_code, 200, response.content)
        response = self.call(
            "patch", f"/posts/{post.id}", self.member, {"content": "C"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.call("delete", f"/posts/{post.id}", self.member).status_code,
            403,
        )
        self.assertEqual(
            self.call("delete", f"/posts/{post.id}", self.chief).status_code,
            204,
        )

    def test_patch_without_flags_keeps_members_only(self):
        post = self.post("Hidden", host_group=self.group, members_only=True)
        self.call("patch", f"/posts/{post.id}", self.author, {"content": "X"})
        post.refresh_from_db()
        self.assertTrue(post.members_only)

    def test_moving_a_post_out_of_its_group_needs_the_alliance_right(self):
        alliance_author = make_user("poster", perms=("add_evepost",))
        chief_poster = make_user("chief poster", perms=("add_evepost",))
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="EU", user=chief_poster
        )
        for user, writer in (
            # Without the right to post to the alliance.
            (self.author, self.author),
            (self.chief, self.author),
            # With it, but the post is someone else's.
            (chief_poster, self.author),
        ):
            with self.subTest(user=user.username):
                post = self.post(
                    f"Hidden {user.username}",
                    user=writer,
                    host_group=self.group,
                    members_only=True,
                )
                response = self.call(
                    "patch",
                    f"/posts/{post.id}",
                    user,
                    {
                        "host_group_id": None,
                        "content": "Changed",
                        "tribe_group_ids": [self.group.id],
                    },
                )
                self.assertEqual(response.status_code, 403)
                post.refresh_from_db()
                self.assertEqual(post.host_group_id, self.group.id)
                self.assertTrue(post.members_only)
                self.assertEqual(post.content, "Body")
                self.assertFalse(post.tribe_groups.exists())
                self.assertNotIn(post.id, self.listed())

        superuser = make_user("super")
        superuser.is_superuser = True
        superuser.save()
        for user in (alliance_author, superuser):
            with self.subTest(user=user.username):
                post = self.post(
                    f"Moved by {user.username}",
                    user=alliance_author,
                    host_group=self.group,
                    members_only=True,
                )
                response = self.call(
                    "patch",
                    f"/posts/{post.id}",
                    user,
                    {"host_group_id": None},
                )
                self.assertEqual(response.status_code, 200, response.content)
                self.assertIn(post.id, self.listed())

    def test_only_the_author_opens_a_members_only_post(self):
        superuser = make_user("super")
        superuser.is_superuser = True
        superuser.save()
        for user, status in (
            (self.chief, 403),
            (self.author, 200),
            (superuser, 200),
        ):
            with self.subTest(user=user.username):
                post = self.post(
                    f"Hidden {user.username}",
                    host_group=self.group,
                    members_only=True,
                )
                response = self.call(
                    "patch",
                    f"/posts/{post.id}",
                    user,
                    {"members_only": False, "content": "Changed"},
                )
                self.assertEqual(response.status_code, status)
                post.refresh_from_db()
                refused = status == 403
                self.assertEqual(post.members_only, refused)
                self.assertEqual(
                    post.content, "Body" if refused else "Changed"
                )
                self.assertEqual(post.id in self.listed(), not refused)

    def test_a_chief_still_edits_and_closes_group_posts(self):
        hidden = self.post("Hidden", host_group=self.group, members_only=True)
        shown = self.post("Shown", host_group=self.group)
        for post, members_only in (
            (hidden, True),
            (shown, False),
            (shown, True),
        ):
            with self.subTest(post=post.title, members_only=members_only):
                response = self.call(
                    "patch",
                    f"/posts/{post.id}",
                    self.chief,
                    {"members_only": members_only, "content": "Edited"},
                )
                self.assertEqual(response.status_code, 200, response.content)
                post.refresh_from_db()
                self.assertEqual(post.members_only, members_only)
                self.assertEqual(post.content, "Edited")

    def test_a_refused_campaign_leaves_the_post_unchanged(self):
        post = self.post("Group post", host_group=self.group)
        response = self.call(
            "patch",
            f"/posts/{post.id}",
            self.author,
            {"campaign_id": 999999, "tribe_group_ids": [self.group.id]},
        )
        self.assertGreaterEqual(response.status_code, 400)
        self.assertFalse(post.tribe_groups.exists())
