from django.contrib.auth.models import User
from django.test import Client, override_settings

from app.test import TestCase
from subscriptions.models import UserSubscription
from subscriptions.router import shared_secret_matches

BASE_URL = "/api/subscriptions/"


class SubscriptionRouterTestCase(TestCase):
    """Test cases for the subscriptions router."""

    def setUp(self):
        # create test client
        self.client = Client()

        super().setUp()

    def test_subscriptions(self):
        response = self.client.get(
            f"{BASE_URL}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(0, len(response.json()))

        data = {"id": 1, "user_id": self.user.id, "subscription": "sub_1"}

        response = self.client.post(
            f"{BASE_URL}",
            data=data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(201, response.status_code)

        response = self.client.get(
            f"{BASE_URL}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        subs = response.json()
        self.assertEqual(1, len(subs))
        self.assertEqual("sub_1", subs[0]["subscription"])


class SharedSecretTestCase(TestCase):
    def make_sub(self):

        owner = User.objects.create(username="sub-owner")
        return UserSubscription.objects.create(user=owner, subscription="s")

    def test_empty_secret_never_matches(self):

        with override_settings(SHARED_SECRET=""):
            self.assertFalse(shared_secret_matches(""))
            self.assertFalse(shared_secret_matches(None))

    def test_only_the_configured_secret_deletes_another_users_subscription(
        self,
    ):

        sub = self.make_sub()
        with override_settings(SHARED_SECRET="s3cret-value"):
            wrong = self.client.delete(
                f"{BASE_URL}{sub.id}?code=nope",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(403, wrong.status_code)
            right = self.client.delete(
                f"{BASE_URL}{sub.id}?code=s3cret-value",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(204, right.status_code)

    def test_unset_secret_does_not_let_an_empty_code_delete(self):

        sub = self.make_sub()
        with override_settings(SHARED_SECRET=""):
            response = self.client.delete(
                f"{BASE_URL}{sub.id}?code=",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(403, response.status_code)
