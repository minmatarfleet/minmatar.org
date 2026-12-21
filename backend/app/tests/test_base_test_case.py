"""The base TestCase starts each test without another test's leftovers."""

from app.test import TestCase
from fleets.helpers import voice_options
from groups.helpers import feature_access


class ProcessCacheTests(TestCase):
    def test_setup_empties_the_process_caches(self):
        """A feature another test wired would change this one's queries."""
        # pylint: disable=protected-access
        feature_access._load_feature_cache()
        voice_options._options()
        self.assertIsNotNone(feature_access._feature_cache)
        self.assertIsNotNone(voice_options._snapshot)

        self.user.delete()
        super().setUp()

        self.assertIsNone(feature_access._feature_cache)
        self.assertIsNone(voice_options._snapshot)
