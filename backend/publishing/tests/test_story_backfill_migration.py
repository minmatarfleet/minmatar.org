"""Migration 0004: every existing submission becomes a one-channel story,
and the two publishing groups exist (#3654)."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, tag

BEFORE = [("publishing", "0003_stories")]
AFTER = [("publishing", "0004_story_backfill_and_groups")]


@tag("migration")
class StoryBackfillMigrationTestCase(TransactionTestCase):
    def _executor(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        return executor

    def tearDown(self):
        executor = self._executor()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_each_submission_gets_a_story_matching_its_state(self):
        executor = self._executor()
        executor.migrate(BEFORE)
        old = executor.loader.project_state(BEFORE).apps
        user_model = old.get_model("auth", "User")
        submission_model = old.get_model("publishing", "Submission")
        approver = user_model.objects.create(username="approver")

        def make(status, **fields):
            return submission_model.objects.create(
                kind="video", source="member", status=status, **fields
            ).pk

        waiting = make("waiting", title="Brawl in Amamake")
        published = make(
            "published", caption="Outnumbered", decided_by=approver
        )
        denied = make("denied", decision_note="Too dark")
        failed_check = make("failed_check")

        executor = self._executor()
        executor.migrate(AFTER)
        new = executor.loader.project_state(AFTER).apps
        submission_model = new.get_model("publishing", "Submission")
        group_model = new.get_model("auth", "Group")

        def story(pk):
            return (
                submission_model.objects.select_related("story")
                .get(pk=pk)
                .story
            )

        self.assertEqual(story(waiting).status, "open")
        self.assertEqual(story(waiting).title, "Brawl in Amamake")
        self.assertEqual(story(published).status, "approved")
        self.assertEqual(story(published).approved_by_id, approver.pk)
        self.assertEqual(story(published).title, "Outnumbered")
        self.assertEqual(story(denied).status, "sent_back")
        self.assertEqual(story(denied).sent_back_note, "Too dark")
        self.assertEqual(story(failed_check).status, "open")
        self.assertEqual(
            story(failed_check).title, f"Submission {failed_check}"
        )
        editors = group_model.objects.get(name="Media Editors")
        self.assertTrue(
            editors.permissions.filter(codename="approve_submission").exists()
        )
        self.assertTrue(
            group_model.objects.filter(name="Media Submitters").exists()
        )
