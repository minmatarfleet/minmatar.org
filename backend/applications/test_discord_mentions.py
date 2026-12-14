"""The application thread pings the applicant and the recruiters, no one else.

The applicant writes the description in the starter post, so an @everyone,
@here or role mention typed into it must not ping anyone.
"""

from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from applications.discord import (
    application_starter_mentions,
    create_application_thread,
)


def _application():
    application = Mock(corporation_id=98000001)
    application.user.discord_user.id = 111222333
    return application


class ApplicationThreadMentionsTestCase(SimpleTestCase):
    def test_only_applicant_and_recruiter_role_can_be_pinged(self):
        with patch(
            "applications.discord.recruiter_role_id", return_value=444555
        ):
            mentions = application_starter_mentions(_application(), Mock())

        self.assertEqual(
            {"parse": [], "users": ["111222333"], "roles": ["444555"]},
            mentions,
        )

    def test_no_recruiter_role_pings_only_the_applicant(self):
        with patch(
            "applications.discord.recruiter_role_id", return_value=None
        ):
            mentions = application_starter_mentions(_application(), Mock())

        self.assertEqual(
            {"parse": [], "users": ["111222333"], "roles": []}, mentions
        )

    def test_thread_is_created_with_the_mention_allowlist(self):
        application = _application()
        application.description = "@everyone <@&999> hire me"
        with (
            patch("applications.discord.discord") as discord_mock,
            patch("applications.discord.EveCorporation"),
            patch(
                "applications.discord.application_thread_title",
                return_value="Pilot - Corp",
            ),
            patch(
                "applications.discord.application_starter_message",
                return_value="@everyone <@&999> hire me",
            ),
            patch(
                "applications.discord.recruiter_role_id", return_value=444555
            ),
        ):
            discord_mock.create_forum_thread.return_value.json.return_value = {
                "id": "777"
            }
            thread_id = create_application_thread(application)

        self.assertEqual(777, thread_id)
        kwargs = discord_mock.create_forum_thread.call_args.kwargs
        self.assertEqual(
            {"parse": [], "users": ["111222333"], "roles": ["444555"]},
            kwargs["allowed_mentions"],
        )
