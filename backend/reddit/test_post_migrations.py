"""Reddit's data migrations, run on rows from before them."""

from datetime import datetime, time, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, tag

from discord.models import DiscordChannel, DiscordGuild
from reddit.models import RedditPost, RedditPostTemplate
from reddit.tests_corporation_posts import SUBMITTED


@tag("migration")
class PostTemplateMigrationTestCase(TransactionTestCase):
    """0009/0010 turn the old last_* fields into RedditPost rows."""

    before = [("reddit", "0008_reminder_only_and_drop_alliance_posts")]
    after = [("reddit", "0010_drop_last_fields")]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        with patch("builtins.print"):
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_history_and_channel_are_carried_over(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.before)
        old = executor.loader.project_state(self.before).apps
        corporation = old.get_model("eveonline", "EveCorporation").objects
        corporation = corporation.create(corporation_id=98000050, name="Old")
        # Only reddit goes back, so discord's tables have today's columns.
        guild = DiscordGuild.objects.create(guild_id=424242, name="Test guild")
        channel = DiscordChannel.objects.create(
            channel_id=777, guild=guild, name="recruiting", channel_type="text"
        )
        posts = old.get_model("reddit", "RedditScheduledPost").objects
        slot = datetime(2026, 10, 15, 17, 0, tzinfo=dt_timezone.utc)
        posts.create(
            corporation=corporation,
            subreddit="evejobs",
            title="Join",
            content="Body",
            posting_day="thursday",
            posting_time=time(17, 0),
            discord_channel_id=777,
            last_scheduled_on=slot.date(),
            last_reminder_at=slot + timedelta(minutes=2),
            last_post_at=slot - timedelta(days=3),
            last_reddit_post_url=SUBMITTED["url"],
            last_reddit_post_title="Join",
        )
        posts.create(title="Alliance", content="Body", subreddit="evejobs")

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        with patch("builtins.print"):
            executor.migrate(self.after)
        new = executor.loader.project_state(self.after).apps

        (template,) = new.get_model(
            "reddit", "RedditPostTemplate"
        ).objects.all()
        self.assertEqual(channel.pk, template.discord_channel_id)
        rows = {
            (row.scheduled_for, row.status, row.reddit_url)
            for row in template.posts.all()
        }
        self.assertEqual(
            {
                (slot, "reminded", ""),
                (None, "posted", SUBMITTED["url"]),
            },
            rows,
        )


@tag("migration")
class RestoreCorporationPostsTestCase(TransactionTestCase):
    """0011 puts back the corporation posts 0008 deleted; 0012 then puts
    them in the rotation."""

    before = [("reddit", "0010_drop_last_fields")]
    after = [("reddit", "0012_rotation")]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        with patch("builtins.print"):
            executor.migrate(executor.loader.graph.leaf_nodes())

    def migrate(self, corporation_ids, existing_title=None):
        executor = MigrationExecutor(connection)
        executor.migrate(self.before)
        old = executor.loader.project_state(self.before).apps
        corporations = old.get_model("eveonline", "EveCorporation").objects
        for corporation_id in corporation_ids:
            corporation = corporations.create(
                corporation_id=corporation_id, name=f"Corp {corporation_id}"
            )
            if existing_title:
                old.get_model("reddit", "RedditPostTemplate").objects.create(
                    corporation=corporation,
                    title=existing_title,
                    content="Body",
                )
        old.get_model("discord", "DiscordGuild").objects.get_or_create(
            guild_id=1041384161505722368, defaults={"name": "Minmatar Fleet"}
        )
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        with patch("builtins.print") as printed:
            executor.migrate(self.after)
        return " ".join(str(c.args[0]) for c in printed.call_args_list)

    def test_restores_posts_into_the_rotation(self):
        output = self.migrate([98726134, 98741376])
        templates = {
            t.corporation.corporation_id: t
            for t in RedditPostTemplate.objects.select_related(
                "corporation", "discord_channel"
            )
        }
        rats = templates[98726134]
        self.assertEqual("rats", rats.discord_channel.name)
        self.assertEqual(1267941181732556902, rats.discord_channel.channel_id)
        self.assertTrue(rats.title.startswith("Rattini Tribe"))
        self.assertEqual("evejobs", rats.subreddit)
        self.assertEqual("discord_reminder", rats.delivery_method)
        self.assertTrue(rats.approved)
        self.assertTrue(rats.in_rotation)
        self.assertEqual("normal", rats.priority)
        (post,) = rats.posts.all()
        self.assertEqual(RedditPost.POSTED, post.status)
        self.assertIn("reddit.com", post.reddit_url)
        self.assertEqual(post.created_at, post.delivered_at)
        self.assertEqual("high", templates[98741376].priority)
        self.assertIn("Not restoring The Dark Tribe", output)
        self.assertNotIn("FL33T", output)

    def test_keeps_a_post_the_ceo_already_made_paused(self):
        self.migrate([98726134], existing_title="Written since the deploy")
        (template,) = RedditPostTemplate.objects.all()
        self.assertEqual("Written since the deploy", template.title)
        # It never had a day, so it waits for the CEO to resume it.
        self.assertTrue(template.paused)


@tag("migration")
class AllianceAccountMigrationTestCase(TransactionTestCase):
    """0013 moves the reminder-only posts to the alliance account."""

    before = [("reddit", "0012_rotation")]
    after = [("reddit", "0013_alliance_account_default")]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        with patch("builtins.print"):
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_reminders_move_to_the_alliance_account(self):
        executor = MigrationExecutor(connection)
        with patch("builtins.print"):
            executor.migrate(self.before)
        old = executor.loader.project_state(self.before).apps
        corporations = old.get_model("eveonline", "EveCorporation").objects
        templates = old.get_model("reddit", "RedditPostTemplate").objects
        for corporation_id, method in (
            (1, "discord_reminder"),
            (2, "automatic"),
        ):
            templates.create(
                corporation=corporations.create(
                    corporation_id=corporation_id, name=f"Corp {method}"
                ),
                title="Title",
                content="Body",
                delivery_method=method,
            )
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        with patch("builtins.print"):
            executor.migrate(self.after)
        self.assertEqual(
            {1: "alliance", 2: "automatic"},
            dict(
                RedditPostTemplate.objects.values_list(
                    "corporation__corporation_id", "delivery_method"
                )
            ),
        )
