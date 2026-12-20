"""A draft or trashed post is for its author; a hidden campaign's slug is not
printed on a published post."""

from django.contrib.auth.models import User
from django.test import Client

from app.test import TestCase
from app.testing import auth_headers
from campaigns.models import CampaignStatus
from campaigns.tests.helpers import make_campaign
from posts.models import EvePost

BASE_URL = "/api/blog"


def _post(author, title, state="published", **fields):
    return EvePost.objects.create(
        title=title,
        slug=title.lower().replace(" ", "-"),
        seo_description="desc",
        content="body",
        state=state,
        user=author,
        **fields,
    )


class UnpublishedPostsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.author = User.objects.create(username="author")
        self.reader = User.objects.create(username="reader")
        self.draft = _post(self.author, "Draft thing", state="draft")
        self.trashed = _post(self.author, "Trashed thing", state="trash")
        self.live = _post(self.author, "Live thing")

    def _titles(self, user=None):
        headers = auth_headers(user) if user else {}
        response = self.client.get(f"{BASE_URL}/posts", **headers)
        self.assertEqual(response.status_code, 200)
        return {row["title"] for row in response.json()}

    def test_the_list_hides_drafts_and_trash_from_everyone_else(self):
        for viewer in (None, self.reader):
            self.assertEqual(self._titles(viewer), {"Live thing"})

    def test_the_author_still_sees_their_own(self):
        self.assertEqual(
            self._titles(self.author),
            {"Live thing", "Draft thing", "Trashed thing"},
        )

    def test_a_single_draft_reads_as_missing_to_others(self):
        for post in (self.draft, self.trashed):
            for headers in ({}, auth_headers(self.reader)):
                response = self.client.get(
                    f"{BASE_URL}/posts/{post.pk}", **headers
                )
                self.assertEqual(response.status_code, 404)
            self.assertEqual(
                self.client.get(
                    f"{BASE_URL}/posts/{post.pk}", **auth_headers(self.author)
                ).status_code,
                200,
            )


class PostCampaignSlugTestCase(TestCase):
    def test_a_hidden_campaigns_slug_is_not_printed(self):
        author = User.objects.create(username="writer")
        campaign = make_campaign(
            slug="quiet-push",
            short_code="QP",
            status=CampaignStatus.ACTIVE,
            undisclosed=True,
        )
        post = _post(author, "About a push", campaign=campaign)
        reader = User.objects.create(username="reader2")
        for headers in ({}, auth_headers(reader)):
            body = (
                Client().get(f"{BASE_URL}/posts/{post.pk}", **headers).json()
            )
            self.assertIsNone(body["campaign_slug"])
            self.assertIsNone(body["campaign_id"])
