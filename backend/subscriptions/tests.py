import json

from django.contrib.auth.models import User
from django.test import Client, override_settings

from app.test import TestCase
from subscriptions.models import UserSubscription
from subscriptions.validation import (
    MAX_SUBSCRIPTIONS_PER_USER,
    parse_subscription,
)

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

        data = {
            "id": 1,
            "user_id": self.user.id,
            "subscription": json.dumps(
                {
                    "endpoint": "https://fcm.googleapis.com/fcm/send/abc",
                    "keys": {"p256dh": "k", "auth": "a"},
                }
            ),
        }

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
        self.assertEqual(data["subscription"], subs[0]["subscription"])


class PushEndpointTestCase(TestCase):
    """Only https endpoints on a browser push service are stored."""

    def post(self, endpoint):
        subscription = {
            "endpoint": endpoint,
            "keys": {"p256dh": "key", "auth": "auth"},
        }
        return self.client.post(
            BASE_URL,
            data={"subscription": json.dumps(subscription)},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_known_push_services_are_accepted(self):
        for endpoint in (
            "https://fcm.googleapis.com/fcm/send/abc",
            "https://updates.push.services.mozilla.com/wpush/v2/abc",
            "https://wns2-par02p.notify.windows.com/w/?token=abc",
            "https://web.push.apple.com/abc",
        ):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(201, self.post(endpoint).status_code)

    def test_other_endpoints_are_refused(self):
        for endpoint in (
            "http://fcm.googleapis.com/fcm/send/abc",
            "https://169.254.169.254/latest",
            "https://internal.example.org/hook",
            "https://fcm.googleapis.com.evil.example/x",
            "https://fcm.googleapis.com:8443/x",
            "https://user:pw@fcm.googleapis.com/x",
            "ftp://fcm.googleapis.com/x",
            "",
        ):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(400, self.post(endpoint).status_code)
        self.assertEqual(0, UserSubscription.objects.count())

    def test_text_that_is_not_a_subscription_is_refused(self):
        response = self.client.post(
            BASE_URL,
            data={"subscription": "sub_1"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(400, response.status_code)

    def test_a_pilot_keeps_a_bounded_number_of_subscriptions(self):
        for i in range(MAX_SUBSCRIPTIONS_PER_USER + 3):
            self.post(f"https://fcm.googleapis.com/fcm/send/{i}")
        self.assertEqual(
            MAX_SUBSCRIPTIONS_PER_USER,
            UserSubscription.objects.filter(user=self.user).count(),
        )

    def test_the_send_side_drops_a_stored_bad_endpoint(self):
        self.assertIsNone(
            parse_subscription('{"endpoint": "http://10.0.0.1"}')
        )


class DeleteScopeTestCase(TestCase):
    def make_sub(self, user):
        return UserSubscription.objects.create(user=user, subscription="s")

    def delete(self, sub, query=""):
        return self.client.delete(
            f"{BASE_URL}{sub.id}{query}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_another_users_subscription_is_not_deleted_even_with_a_code(self):
        owner = User.objects.create(username="sub-owner")
        sub = self.make_sub(owner)
        with override_settings(SHARED_SECRET="s3cret-value"):
            response = self.delete(sub, "?code=s3cret-value")
        self.assertEqual(403, response.status_code)
        self.assertTrue(UserSubscription.objects.filter(pk=sub.pk).exists())

    def test_own_subscription_is_deleted(self):
        sub = self.make_sub(self.user)
        self.assertEqual(204, self.delete(sub).status_code)
        self.assertFalse(UserSubscription.objects.filter(pk=sub.pk).exists())
